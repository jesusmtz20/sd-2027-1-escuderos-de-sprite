"""
Registro ORQUESTA la creación del envío con una saga (patrón de
preautorización / retención, sección 7 del PRD):

    1. Cobros.preautorizar ──rechazo──▶ CANCELADO (PAGO_RECHAZADO), sin guía
    2. generar guía
    3. Gestión.registrar  ──falla tras reintentos──▶ compensar ▶ CANCELADO (FALLA_SERVICIO)
    4. Cobros.capturar    ──falla tras reintentos──▶ compensar ▶ CANCELADO (FALLA_SERVICIO)
    5. CONFIRMADO + notificación con la guía

Compensar = cancelar en Gestión (si alcanzó a guardarse) + liberar la retención
en Cobros. No hay transacción distribuida (2PC): cada paso es local a su base,
idempotente y con reintentos. Si una compensación también falla, el envío
queda marcado `requiere_conciliacion` y el comando `conciliar_envios` la termina.
"""

import logging
import uuid
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db import DatabaseError, IntegrityError, OperationalError, transaction
from django.utils import timezone

from logistica_comun import geografia
from logistica_comun.autenticacion import Actor
from logistica_comun.errores import (
    ClaveIdempotenciaReutilizada,
    ErrorDeDominio,
    NoEncontrado,
    ServicioNoDisponible,
    SolicitudEnProceso,
)
from logistica_comun.idempotencia import huella
from logistica_comun.reintentos import con_reintentos

from . import clientes, guias
from .models import AvisoPendiente, Envio

logger = logging.getLogger("logistica.registro")

REINTENTABLES = (ServicioNoDisponible, OperationalError)  # fallas transitorias
FALLAS = (ErrorDeDominio, DatabaseError)  # cualquier cosa que impida completar un paso


@dataclass
class ResultadoCreacion:
    envio: Envio
    reutilizado: bool  # True si es la respuesta guardada de una solicitud repetida


# ---------------------------------------------------------------------------
# Utilidades de resiliencia
# ---------------------------------------------------------------------------
def _reintentar(funcion, *args, **kwargs):
    cfg = settings.REINTENTOS
    return con_reintentos(
        funcion,
        *args,
        intentos=cfg["INTENTOS"],
        espera_base_s=cfg["ESPERA_BASE_S"],
        espera_maxima_s=cfg["ESPERA_MAXIMA_S"],
        reintentables=REINTENTABLES,
        al_reintentar=lambda n, exc: logger.warning("Intento %s de %s falló: %s", n, funcion.__name__, exc),
        **kwargs,
    )


def _intentar(funcion, *args, **kwargs) -> bool:
    """Ejecuta un paso con reintentos; regresa False en vez de lanzar la excepción."""
    try:
        _reintentar(funcion, *args, **kwargs)
        return True
    except FALLAS as exc:
        logger.error("No se pudo completar %s: %s", funcion.__name__, exc)
        return False


# ---------------------------------------------------------------------------
# Creación del envío
# ---------------------------------------------------------------------------
def _huella(datos: dict) -> str:
    sin_pago = {clave: valor for clave, valor in datos.items() if clave != "pago"}
    sin_pago["tarjeta_final"] = datos["pago"]["numero_tarjeta"][-4:]
    return huella(sin_pago)


def _respuesta_idempotente(envio: Envio, huella_actual: str) -> ResultadoCreacion:
    if envio.huella_solicitud != huella_actual:
        raise ClaveIdempotenciaReutilizada(
            "Esta Idempotency-Key ya se usó con datos diferentes. Genera una clave nueva para otra solicitud."
        )
    if envio.estado == Envio.Estado.PENDIENTE_PAGO:
        raise SolicitudEnProceso("Tu solicitud anterior con esta clave sigue en proceso. Consulta en unos segundos.")
    return ResultadoCreacion(envio=envio, reutilizado=True)


def crear_envio(*, actor: Actor, datos: dict, clave_idempotencia: str) -> ResultadoCreacion:
    huella_actual = _huella(datos)
    existente = Envio.objects.filter(cliente_id=actor.id, clave_idempotencia=clave_idempotencia).first()
    if existente:
        return _respuesta_idempotente(existente, huella_actual)

    paquete = datos["paquete"]
    cotizacion = _reintentar(
        clientes.cotizar,
        origen_estado=datos["origen"]["estado"],
        destino_estado=datos["destino"]["estado"],
        peso_kg=paquete["peso_kg"],
        largo_cm=paquete["largo_cm"],
        ancho_cm=paquete["ancho_cm"],
        alto_cm=paquete["alto_cm"],
        servicio=datos["servicio"],
        recoleccion_domicilio=datos["modalidad"] == Envio.Modalidad.RECOLECCION_DOMICILIO,
        valor_declarado=paquete["valor_declarado"],
    )

    try:
        with transaction.atomic():
            envio = Envio.objects.create(
                cliente_id=actor.id,
                clave_idempotencia=clave_idempotencia,
                huella_solicitud=huella_actual,
                servicio=datos["servicio"],
                modalidad=datos["modalidad"],
                remitente=dict(datos["remitente"]),
                origen=dict(datos["origen"]),
                destinatario=dict(datos["destinatario"]),
                destino=dict(datos["destino"]),
                origen_estado=datos["origen"]["estado"],
                destino_estado=datos["destino"]["estado"],
                peso_kg=paquete["peso_kg"],
                largo_cm=paquete["largo_cm"],
                ancho_cm=paquete["ancho_cm"],
                alto_cm=paquete["alto_cm"],
                descripcion_contenido=paquete["descripcion_contenido"],
                valor_declarado=paquete["valor_declarado"],
                cotizacion=cotizacion,
                costo_total=Decimal(cotizacion["total"]),
                region=geografia.region_de(datos["origen"]["estado"]),
            )
    except IntegrityError:
        # Llegó al mismo tiempo otra solicitud con la misma clave.
        existente = Envio.objects.get(cliente_id=actor.id, clave_idempotencia=clave_idempotencia)
        return _respuesta_idempotente(existente, huella_actual)

    return ResultadoCreacion(envio=_ejecutar_saga(envio, datos["pago"]), reutilizado=False)


def _ejecutar_saga(envio: Envio, pago: dict) -> Envio:
    # Paso 1: preautorizar (retener fondos sin cobrar)
    try:
        transaccion = _reintentar(
            clientes.preautorizar,
            clave_idempotencia=f"preauth-{envio.id}",
            referencia_envio=envio.id,
            cliente_id=envio.cliente_id,
            monto=envio.costo_total,
            tarjeta=pago,
        )
    except FALLAS as exc:
        logger.error("Envío %s: Cobros no respondió al preautorizar: %s", envio.id, exc)
        # Por si la retención alcanzó a registrarse antes de la falla.
        if not _intentar(clientes.anular_por_referencia, envio.id):
            envio.requiere_conciliacion = True
        return _cancelar(
            envio,
            Envio.MotivoCancelacion.FALLA_SERVICIO,
            "El servicio de pagos no está disponible en este momento. No se realizó ningún cargo.",
        )

    envio.transaccion_id = transaccion["id"]
    if transaccion["estado"] != "PREAUTORIZADA":
        return _cancelar(
            envio,
            Envio.MotivoCancelacion.PAGO_RECHAZADO,
            transaccion["motivo_rechazo"] or "El banco rechazó el pago.",
        )

    # Paso 2: generar la guía (solo con pago aprobado)
    envio.guia = _generar_guia_unica(envio)
    envio.save(update_fields=["transaccion_id", "guia", "actualizado_en"])

    # Paso 3: registrar el envío en Gestión de detalles
    try:
        _reintentar(
            clientes.registrar_en_gestion,
            envio_id=envio.id,
            guia=envio.guia,
            modalidad=envio.modalidad,
            servicio=envio.servicio,
            origen_estado=envio.origen_estado,
            origen_ciudad=envio.origen["ciudad"],
            destino_estado=envio.destino_estado,
            destino_ciudad=envio.destino["ciudad"],
            peso_facturable_kg=envio.cotizacion["peso_facturable_kg"],
            region=envio.region,
        )
    except FALLAS as exc:
        logger.error("Envío %s: Gestión de detalles no pudo guardarlo: %s", envio.guia, exc)
        _compensar(envio, "Gestión de detalles no pudo registrar el envío.")
        return _cancelar(
            envio,
            Envio.MotivoCancelacion.FALLA_SERVICIO,
            "No pudimos registrar tu envío. La preautorización se anuló y no se realizó ningún cargo.",
        )

    # Paso 4: capturar el pago (ahora sí se cobra)
    try:
        _reintentar(clientes.capturar, envio.transaccion_id)
    except FALLAS as exc:
        logger.error("Envío %s: no se pudo capturar el pago: %s", envio.guia, exc)
        _compensar(envio, "No se pudo completar el cobro.")
        return _cancelar(
            envio,
            Envio.MotivoCancelacion.FALLA_SERVICIO,
            "No pudimos completar el cobro. La preautorización se anuló y no se realizó ningún cargo.",
        )

    # Paso 5: confirmar y avisar
    envio.estado = Envio.Estado.CONFIRMADO
    envio.confirmado_en = timezone.now()
    envio.save()
    _notificar(envio, "ENVIO_CONFIRMADO", {"total": str(envio.costo_total), "instruccion": _instruccion(envio)})
    logger.info("Envío %s CONFIRMADO", envio.guia)
    return envio


def _generar_guia_unica(envio: Envio) -> str:
    anio = timezone.localdate().year
    for _ in range(5):
        guia = guias.generar_guia(envio.origen_estado, envio.destino_estado, anio)
        if not Envio.objects.filter(guia=guia).exists():
            return guia
    raise ServicioNoDisponible("No se pudo generar un número de guía único.")


def _compensar(envio: Envio, motivo: str) -> None:
    """Deshace los pasos que alcanzaron a completarse. Cada llamada es idempotente."""
    ok_gestion = _intentar(clientes.cancelar_en_gestion_por_sistema, guia=envio.guia, motivo=motivo)
    # `reembolsar` anula la retención si no se había cobrado, o devuelve el cobro si ya se capturó.
    ok_cobro = _intentar(clientes.reembolsar, envio.transaccion_id)
    if not (ok_gestion and ok_cobro):
        envio.requiere_conciliacion = True


def _cancelar(envio: Envio, motivo: str, detalle: str) -> Envio:
    envio.estado = Envio.Estado.CANCELADO
    envio.motivo_cancelacion = motivo
    envio.detalle_cancelacion = detalle
    envio.cancelado_en = timezone.now()
    envio.save()
    tipo = "PAGO_RECHAZADO" if motivo == Envio.MotivoCancelacion.PAGO_RECHAZADO else "ENVIO_CANCELADO_FALLA"
    _notificar(envio, tipo, {"motivo": detalle})
    logger.info("Envío %s CANCELADO (%s)", envio.id, motivo)
    return envio


def _instruccion(envio: Envio) -> str:
    if envio.modalidad == Envio.Modalidad.RECOLECCION_DOMICILIO:
        return "Un repartidor pasará por tu paquete al domicilio de origen."
    return f"Lleva tu paquete a nuestra sucursal en {geografia.nombre_estado(envio.origen_estado)}."


def _notificar(envio: Envio, tipo: str, datos: dict) -> None:
    """
    Avisar es importante pero no crítico: si Notificaciones está caído, el envío
    NO se revierte. El aviso se guarda en AvisoPendiente y el conciliador lo
    reenvía cuando Notificaciones vuelve (así el remitente siempre recibe su guía).
    """
    con_guia = envio.estado == Envio.Estado.CONFIRMADO or tipo == "ENVIO_CANCELADO_CLIENTE"
    aviso = {
        "tipo": tipo,
        "envio_id": str(envio.id),
        "guia": envio.guia if con_guia else None,
        "cliente_id": envio.cliente_id,
        "remitente": envio.remitente,
        "destinatario": envio.destinatario,
        "datos": datos,
    }
    if not _intentar(clientes.notificar, **aviso):
        AvisoPendiente.objects.create(envio_id=envio.id, tipo=tipo, payload=aviso)
        logger.warning("Aviso %s del envío %s queda pendiente de reenvío", tipo, envio.id)


def reenviar_avisos_pendientes(limite: int = 100) -> int:
    enviados = 0
    for aviso in AvisoPendiente.objects.order_by("creado_en")[:limite]:
        try:
            clientes.notificar(**aviso.payload)
        except FALLAS as exc:
            aviso.intentos += 1
            aviso.ultimo_error = str(exc)[:500]
            aviso.save(update_fields=["intentos", "ultimo_error"])
        else:
            aviso.delete()
            enviados += 1
    return enviados


# ---------------------------------------------------------------------------
# Consultas y cancelación por el cliente
# ---------------------------------------------------------------------------
def obtener_envio(*, actor: Actor, identificador: str) -> Envio:
    """Busca por guía o por ID. Un cliente solo ve sus propios envíos (404 si no es suyo)."""
    consulta = Envio.objects.filter(cliente_id=actor.id)
    try:
        envio = consulta.filter(id=uuid.UUID(identificador)).first()
    except ValueError:
        envio = consulta.filter(guia=identificador.strip().upper()).first()
    if envio is None:
        raise NoEncontrado("No encontramos ese envío entre los tuyos.")
    return envio


def listar_envios(*, actor: Actor, estado: str | None = None):
    consulta = Envio.objects.filter(cliente_id=actor.id)
    if estado:
        consulta = consulta.filter(estado=estado)
    return consulta


def cancelar_envio(*, actor: Actor, identificador: str) -> Envio:
    envio = obtener_envio(actor=actor, identificador=identificador)
    if envio.estado == Envio.Estado.CANCELADO:
        return envio  # idempotente
    if envio.estado != Envio.Estado.CONFIRMADO:
        raise SolicitudEnProceso("El envío aún se está procesando; intenta en unos segundos.")

    # Gestión decide si todavía se puede (lanza TransicionNoPermitida → 409 si el paquete ya está en nuestras manos).
    _reintentar(clientes.cancelar_en_gestion_por_cliente, guia=envio.guia, cliente_id=actor.id)

    reembolsado = _intentar(clientes.reembolsar, envio.transaccion_id)
    envio.reembolso_estado = Envio.EstadoReembolso.COMPLETADO if reembolsado else Envio.EstadoReembolso.PENDIENTE
    envio.requiere_conciliacion = not reembolsado
    envio.estado = Envio.Estado.CANCELADO
    envio.motivo_cancelacion = Envio.MotivoCancelacion.CANCELADO_POR_CLIENTE
    envio.detalle_cancelacion = "Cancelado por el cliente."
    envio.cancelado_en = timezone.now()
    envio.save()

    if reembolsado:
        detalle = f"Reembolsamos ${envio.costo_total} MXN a tu tarjeta."
    else:
        detalle = f"Tu reembolso de ${envio.costo_total} MXN está en proceso."
    _notificar(envio, "ENVIO_CANCELADO_CLIENTE", {"detalle_reembolso": detalle})
    return envio


# ---------------------------------------------------------------------------
# Conciliación (la ejecuta periódicamente el comando `conciliar_envios`)
# ---------------------------------------------------------------------------
def conciliar(*, minutos: int | None = None) -> dict:
    """
    Repara envíos que quedaron a medias porque el proceso se interrumpió o una
    compensación falló:
      - PENDIENTE_PAGO viejo: si Gestión ya lo tiene y el pago se puede capturar,
        se completa (recuperación hacia adelante); si no, se cancela y se libera el dinero.
      - requiere_conciliacion: se reintenta la compensación pendiente.
    """
    minutos = settings.CONCILIACION_MINUTOS if minutos is None else minutos
    limite = timezone.now() - timedelta(minutes=minutos)
    resultado = {"completados": 0, "cancelados": 0, "compensados": 0, "avisos_reenviados": 0}

    for envio in Envio.objects.filter(estado=Envio.Estado.PENDIENTE_PAGO, actualizado_en__lt=limite):
        if _completar_si_es_posible(envio):
            resultado["completados"] += 1
            continue
        if envio.guia:
            _compensar(envio, "Proceso de registro interrumpido.")
        elif not _intentar(clientes.anular_por_referencia, envio.id):
            envio.requiere_conciliacion = True
        _cancelar(
            envio, Envio.MotivoCancelacion.FALLA_SERVICIO, "El registro se interrumpió. No se realizó ningún cargo."
        )
        resultado["cancelados"] += 1

    for envio in Envio.objects.filter(requiere_conciliacion=True, estado=Envio.Estado.CANCELADO):
        if envio.transaccion_id:
            ok = _intentar(clientes.reembolsar, envio.transaccion_id)
        else:
            ok = _intentar(clientes.anular_por_referencia, envio.id)
        if ok and envio.guia and envio.motivo_cancelacion != Envio.MotivoCancelacion.CANCELADO_POR_CLIENTE:
            ok = _intentar(clientes.cancelar_en_gestion_por_sistema, guia=envio.guia, motivo="Conciliación")
        if ok:
            envio.requiere_conciliacion = False
            if envio.reembolso_estado == Envio.EstadoReembolso.PENDIENTE:
                envio.reembolso_estado = Envio.EstadoReembolso.COMPLETADO
            envio.save()
            resultado["compensados"] += 1

    resultado["avisos_reenviados"] = reenviar_avisos_pendientes()
    return resultado


def _completar_si_es_posible(envio: Envio) -> bool:
    if not (envio.guia and envio.transaccion_id):
        return False
    try:
        operativo = clientes.estado_en_gestion(envio.guia)
    except FALLAS:
        return False
    if not operativo or operativo["estado"] == "CANCELADO":
        return False
    if not _intentar(clientes.capturar, envio.transaccion_id):
        return False
    envio.estado = Envio.Estado.CONFIRMADO
    envio.confirmado_en = timezone.now()
    envio.save()
    _notificar(envio, "ENVIO_CONFIRMADO", {"total": str(envio.costo_total), "instruccion": _instruccion(envio)})
    return True
