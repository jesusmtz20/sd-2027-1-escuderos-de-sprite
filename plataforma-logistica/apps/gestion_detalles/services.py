"""
Lógica de Gestión de detalles: registro operativo del envío, acciones del
personal con sus reglas de permiso, cancelaciones y publicación de eventos.

Cada cambio de estado guarda, en UNA sola transacción, el envío, el evento de
bitácora y el mensaje de outbox. Nunca se llama a otro módulo dentro de esa
transacción: eso lo hace después el procesador del outbox.
"""

import logging
from decimal import Decimal

from django.db import transaction
from django.db.models import Q

from apps.common import geografia
from apps.common.autenticacion import Actor
from apps.common.errores import DatosInvalidos, NoEncontrado, Prohibido, TransicionNoPermitida

from . import maquina_estados as me
from .models import Empleado, EnvioOperativo, EventoEnvio, MensajeOutbox, Sucursal

BD = "gestion_detalles"
TIPO_EVENTO = "ESTADO_ENVIO_CAMBIADO"
logger = logging.getLogger("logistica.gestion")

_ESTADOS_LADO_DESTINO = {me.Estado.EN_SUCURSAL_DESTINO, me.Estado.EN_REPARTO, me.Estado.ENTREGADO}
_ESTADOS_EN_DOMICILIO_ORIGEN = {me.Estado.RECOLECCION_ASIGNADA, me.Estado.RECOLECTADO}
_ESTADOS_EN_DOMICILIO_DESTINO = {me.Estado.EN_REPARTO, me.Estado.ENTREGADO}
# Al llegar a estos estados el paquete vuelve a custodia de una sucursal y se libera al repartidor.
_LIBERAN_REPARTIDOR = {me.Estado.CONFIRMADO, me.Estado.RECIBIDO_EN_SUCURSAL, me.Estado.EN_SUCURSAL_DESTINO}


# ---------------------------------------------------------------------------
# Utilidades internas
# ---------------------------------------------------------------------------
def _sucursal_de_estado(codigo_estado: str) -> Sucursal:
    sucursal = Sucursal.objects.filter(estado=codigo_estado, activa=True).order_by("codigo").first()
    if sucursal is None:
        raise DatosInvalidos(f"No hay cobertura (sucursal activa) en {codigo_estado}.")
    return sucursal


def _empleado_activo(actor: Actor) -> Empleado:
    """Valida que el actor de los encabezados sea un empleado registrado con ese rol."""
    empleado = (
        Empleado.objects.select_related("sucursal").filter(identificador=actor.id, rol=actor.rol, activo=True).first()
    )
    if empleado is None:
        raise Prohibido(f"'{actor.id}' no está registrado como {actor.rol} activo.")
    return empleado


def _sucursal_del_evento(envio: EnvioOperativo, estado: str) -> Sucursal:
    referencia = envio.estado_antes_incidencia if estado == me.Estado.INCIDENCIA else estado
    return envio.sucursal_destino if referencia in _ESTADOS_LADO_DESTINO else envio.sucursal_origen


def _ubicacion_publica(envio: EnvioOperativo, estado: str, sucursal: Sucursal) -> dict:
    referencia = envio.estado_antes_incidencia if estado == me.Estado.INCIDENCIA else estado
    if referencia in _ESTADOS_EN_DOMICILIO_ORIGEN:
        ciudad, codigo_estado, nombre_sucursal = envio.origen_ciudad, envio.origen_estado, ""
    elif referencia in _ESTADOS_EN_DOMICILIO_DESTINO:
        ciudad, codigo_estado, nombre_sucursal = envio.destino_ciudad, envio.destino_estado, ""
    else:
        ciudad, codigo_estado, nombre_sucursal = sucursal.ciudad, sucursal.estado, sucursal.nombre
    return {"ciudad": ciudad, "estado": geografia.nombre_estado(codigo_estado), "sucursal": nombre_sucursal}


def _payload(envio: EnvioOperativo, evento: EventoEnvio) -> dict:
    """Datos que viajan a otros módulos. No incluye quién es el repartidor (dato interno)."""
    return {
        "evento_id": str(evento.id),
        "tipo": TIPO_EVENTO,
        "guia": envio.guia,
        "envio_id": str(envio.envio_id),
        "estado": evento.estado,
        "estado_anterior": evento.estado_anterior,
        "modalidad": envio.modalidad,
        "servicio": envio.servicio,
        "origen": {"estado": envio.origen_estado, "ciudad": envio.origen_ciudad},
        "destino": {"estado": envio.destino_estado, "ciudad": envio.destino_ciudad},
        "ubicacion": _ubicacion_publica(envio, evento.estado, evento.sucursal) if evento.sucursal else None,
        "tipo_incidencia": evento.tipo_incidencia,
        "recibido_por": evento.recibido_por,
        "region": envio.region,
        "ocurrido_en": evento.ocurrido_en.isoformat(),
    }


def _registrar_evento(
    envio: EnvioOperativo,
    *,
    estado_anterior: str,
    actor_rol: str,
    actor_id: str,
    repartidor: Empleado | None = None,
    tipo_incidencia: str = "",
    recibido_por: str = "",
    descripcion: str = "",
) -> EventoEnvio:
    """Debe llamarse dentro de transaction.atomic(using=BD)."""
    evento = EventoEnvio.objects.create(
        envio=envio,
        estado_anterior=estado_anterior,
        estado=envio.estado,
        actor_rol=actor_rol,
        actor_id=actor_id,
        sucursal=_sucursal_del_evento(envio, envio.estado),
        repartidor=repartidor,
        tipo_incidencia=tipo_incidencia,
        recibido_por=recibido_por,
        descripcion=descripcion,
    )
    MensajeOutbox.objects.create(evento_id=evento.id, tipo=TIPO_EVENTO, payload=_payload(envio, evento))
    return evento


def _bloquear_envio(guia: str) -> EnvioOperativo:
    try:
        return (
            EnvioOperativo.objects.select_for_update(of=("self",))
            .select_related("sucursal_origen", "sucursal_destino", "repartidor")
            .get(guia=guia)
        )
    except EnvioOperativo.DoesNotExist as exc:
        raise NoEncontrado(f"No existe el envío con guía {guia}.") from exc


# ---------------------------------------------------------------------------
# Operaciones llamadas por Registro
# ---------------------------------------------------------------------------
def registrar_envio(
    *,
    envio_id,
    guia: str,
    modalidad: str,
    servicio: str,
    origen_estado: str,
    origen_ciudad: str,
    destino_estado: str,
    destino_ciudad: str,
    peso_facturable_kg,
    region: str,
) -> EnvioOperativo:
    """Da de alta el envío ya pagado. Idempotente por `envio_id`."""
    if modalidad not in me.Modalidad.TODAS:
        raise DatosInvalidos(f"Modalidad desconocida: {modalidad}.")

    with transaction.atomic(using=BD):
        existente = EnvioOperativo.objects.filter(envio_id=envio_id).first()
        if existente:
            return existente
        envio = EnvioOperativo.objects.create(
            guia=guia,
            envio_id=envio_id,
            modalidad=modalidad,
            servicio=servicio,
            origen_estado=origen_estado,
            origen_ciudad=origen_ciudad,
            destino_estado=destino_estado,
            destino_ciudad=destino_ciudad,
            peso_facturable_kg=Decimal(str(peso_facturable_kg)),
            sucursal_origen=_sucursal_de_estado(origen_estado),
            sucursal_destino=_sucursal_de_estado(destino_estado),
            estado=me.Estado.CONFIRMADO,
            region=region,
        )
        if modalidad == me.Modalidad.RECOLECCION_DOMICILIO:
            descripcion = "Envío confirmado; pendiente de asignar recolección a domicilio."
        else:
            descripcion = f"Envío confirmado; el remitente debe entregarlo en {envio.sucursal_origen.nombre}."
        _registrar_evento(envio, estado_anterior="", actor_rol="SISTEMA", actor_id="registro", descripcion=descripcion)
    logger.info("Envío %s registrado en gestión (%s)", guia, modalidad)
    return envio


def cancelar_por_cliente(*, guia: str, cliente_id: str) -> EnvioOperativo:
    """
    El cliente solo puede cancelar mientras el paquete no esté en manos de la
    empresa. La decisión se toma aquí, con bloqueo de fila, porque Gestión es
    la fuente de verdad del estado operativo.
    """
    with transaction.atomic(using=BD):
        envio = _bloquear_envio(guia)
        if envio.estado == me.Estado.CANCELADO:
            return envio
        if not me.puede_cancelar_cliente(envio.estado, envio.modalidad):
            if envio.modalidad == me.Modalidad.RECOLECCION_DOMICILIO:
                motivo = "el paquete ya fue recolectado por un repartidor"
            else:
                motivo = "el paquete ya fue recibido en sucursal"
            raise TransicionNoPermitida(f"No se puede cancelar: {motivo} (estado actual: {envio.estado}).")
        anterior = envio.estado
        envio.estado = me.Estado.CANCELADO
        envio.repartidor = None
        envio.save()
        _registrar_evento(
            envio,
            estado_anterior=anterior,
            actor_rol="CLIENTE",
            actor_id=cliente_id,
            descripcion="Envío cancelado por el cliente.",
        )
    return envio


def cancelar_por_sistema(*, guia: str, motivo: str) -> EnvioOperativo | None:
    """Compensación de la saga de Registro. Si el envío no llegó a guardarse, no hace nada."""
    with transaction.atomic(using=BD):
        envio = (
            EnvioOperativo.objects.select_for_update(of=("self",))
            .select_related("sucursal_origen", "sucursal_destino")
            .filter(guia=guia)
            .first()
        )
        if envio is None or envio.estado in me.Estado.FINALES:
            return envio
        anterior = envio.estado
        envio.estado = me.Estado.CANCELADO
        envio.repartidor = None
        envio.save()
        _registrar_evento(envio, estado_anterior=anterior, actor_rol="SISTEMA", actor_id="registro", descripcion=motivo)
    return envio


# ---------------------------------------------------------------------------
# Acciones del personal operativo
# ---------------------------------------------------------------------------
def _validar_lado(regla: me.Regla, empleado: Empleado, envio: EnvioOperativo) -> None:
    es_operador = empleado.rol == Empleado.Rol.OPERADOR_SUCURSAL
    es_asignado = envio.repartidor_id is not None and envio.repartidor_id == empleado.id

    if regla.lado == me.Lado.ORIGEN:
        permitido = es_operador and empleado.sucursal_id == envio.sucursal_origen_id
        motivo = f"solo el personal de {envio.sucursal_origen.nombre} puede hacerlo"
    elif regla.lado == me.Lado.DESTINO:
        permitido = es_operador and empleado.sucursal_id == envio.sucursal_destino_id
        motivo = f"solo el personal de {envio.sucursal_destino.nombre} puede hacerlo"
    elif regla.lado == me.Lado.ASIGNADO:
        permitido = es_asignado
        motivo = "solo el repartidor asignado a este paquete puede hacerlo"
    else:  # INVOLUCRADO
        permitido = es_asignado or (
            es_operador and empleado.sucursal_id in (envio.sucursal_origen_id, envio.sucursal_destino_id)
        )
        motivo = "no estás involucrado en este envío"
    if not permitido:
        raise Prohibido(f"No puedes realizar esta acción: {motivo}.")


def _repartidor_para(envio: EnvioOperativo, regla: me.Regla, repartidor_id: str) -> Empleado:
    sucursal = envio.sucursal_origen if regla.lado == me.Lado.ORIGEN else envio.sucursal_destino
    repartidor = Empleado.objects.filter(
        identificador=repartidor_id, rol=Empleado.Rol.REPARTIDOR, activo=True, sucursal=sucursal
    ).first()
    if repartidor is None:
        raise DatosInvalidos(f"'{repartidor_id}' no es un repartidor activo de {sucursal.nombre}.")
    return repartidor


def aplicar_accion(
    *,
    actor: Actor,
    guia: str,
    nuevo_estado: str,
    repartidor_id: str = "",
    recibido_por: str = "",
    tipo_incidencia: str = "",
    descripcion: str = "",
) -> EnvioOperativo:
    empleado = _empleado_activo(actor)

    with transaction.atomic(using=BD):
        envio = _bloquear_envio(guia)
        if not _visible_para(empleado).filter(pk=envio.pk).exists():
            # 404 y no 403: no revelamos envíos de otras sucursales ni de otros repartidores.
            raise NoEncontrado(f"No existe el envío con guía {guia}.")

        regla = me.validar_transicion(
            envio.estado,
            nuevo_estado,
            modalidad=envio.modalidad,
            rol=empleado.rol,
            mismo_hub=envio.mismo_hub,
            estado_antes_incidencia=envio.estado_antes_incidencia,
        )
        _validar_lado(regla, empleado, envio)

        valores = {"repartidor_id": repartidor_id, "recibido_por": recibido_por, "tipo_incidencia": tipo_incidencia}
        faltantes = sorted(campo for campo in regla.requiere if not valores[campo])
        if faltantes:
            raise DatosInvalidos(f"Para pasar a {nuevo_estado} se requiere: {', '.join(faltantes)}.")
        if tipo_incidencia and tipo_incidencia not in me.TIPOS_INCIDENCIA:
            raise DatosInvalidos(f"Tipo de incidencia desconocido. Opciones: {', '.join(me.TIPOS_INCIDENCIA)}.")

        repartidor = _repartidor_para(envio, regla, repartidor_id) if "repartidor_id" in regla.requiere else None

        anterior = envio.estado
        if nuevo_estado == me.Estado.INCIDENCIA:
            envio.estado_antes_incidencia = anterior
        elif anterior == me.Estado.INCIDENCIA:
            envio.estado_antes_incidencia = ""
        if repartidor:
            envio.repartidor = repartidor
        elif nuevo_estado in _LIBERAN_REPARTIDOR:
            envio.repartidor = None
        envio.estado = nuevo_estado
        envio.save()

        if not descripcion and nuevo_estado == me.Estado.INCIDENCIA:
            descripcion = me.TIPOS_INCIDENCIA[tipo_incidencia]
        _registrar_evento(
            envio,
            estado_anterior=anterior,
            actor_rol=empleado.rol,
            actor_id=empleado.identificador,
            repartidor=repartidor,
            tipo_incidencia=tipo_incidencia if nuevo_estado == me.Estado.INCIDENCIA else "",
            recibido_por=recibido_por if nuevo_estado == me.Estado.ENTREGADO else "",
            descripcion=descripcion,
        )
    logger.info("%s: %s → %s por %s", guia, anterior, nuevo_estado, empleado.identificador)
    return envio


# ---------------------------------------------------------------------------
# Consultas
# ---------------------------------------------------------------------------
def _visible_para(empleado: Empleado):
    consulta = EnvioOperativo.objects.select_related("sucursal_origen", "sucursal_destino", "repartidor")
    if empleado.rol == Empleado.Rol.OPERADOR_SUCURSAL:
        return consulta.filter(Q(sucursal_origen=empleado.sucursal) | Q(sucursal_destino=empleado.sucursal))
    return consulta.filter(repartidor=empleado)


def listar_envios(*, actor: Actor, estado: str | None = None):
    empleado = _empleado_activo(actor)
    consulta = _visible_para(empleado)
    if estado:
        consulta = consulta.filter(estado=estado)
    return empleado, consulta


def obtener_envio(*, actor: Actor, guia: str) -> tuple[Empleado, EnvioOperativo]:
    empleado = _empleado_activo(actor)
    envio = _visible_para(empleado).filter(guia=guia).first()
    if envio is None:
        # 404 y no 403: no revelamos que la guía existe en otra sucursal.
        raise NoEncontrado(f"No existe el envío con guía {guia}.")
    return empleado, envio


def repartidores_de(*, actor: Actor):
    empleado = _empleado_activo(actor)
    if empleado.rol != Empleado.Rol.OPERADOR_SUCURSAL:
        raise Prohibido("Solo los operadores de sucursal pueden consultar repartidores.")
    return Empleado.objects.filter(sucursal=empleado.sucursal, rol=Empleado.Rol.REPARTIDOR, activo=True)
