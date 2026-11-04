"""
Lógica de Cobros. Exige CONSISTENCIA FUERTE: cada cambio de estado de una
transacción ocurre dentro de una transacción de base de datos con bloqueo de
fila (SELECT ... FOR UPDATE), y todas las operaciones son idempotentes.
"""

import logging
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.common import geografia
from apps.common.errores import Conflicto, DatosInvalidos, NoEncontrado, TiempoAgotado

from . import pasarela, tarifas
from .models import Recargo, Tarifa, Transaccion

BD = "cobros"
logger = logging.getLogger("logistica.cobros")


# ---------------------------------------------------------------------------
# Cotización
# ---------------------------------------------------------------------------
def cotizar(
    *,
    origen_estado: str,
    destino_estado: str,
    peso_kg: Decimal,
    largo_cm: Decimal,
    ancho_cm: Decimal,
    alto_cm: Decimal,
    servicio: str,
    recoleccion_domicilio: bool,
    valor_declarado: Decimal = Decimal("0"),
) -> dict:
    try:
        origen = geografia.normalizar_estado(origen_estado)
        destino = geografia.normalizar_estado(destino_estado)
    except ValueError as exc:
        raise DatosInvalidos(str(exc)) from exc
    if servicio not in tarifas.Servicio.TODOS:
        raise DatosInvalidos(f"Servicio desconocido. Opciones: {', '.join(tarifas.Servicio.TODOS)}.")

    zona = geografia.calcular_zona(origen, destino)
    try:
        fila = Tarifa.objects.get(servicio=servicio, zona=zona)
    except Tarifa.DoesNotExist as exc:
        raise DatosInvalidos(f"No hay tarifa configurada para {servicio} en zona {zona}.") from exc

    recargos = {
        r.codigo: tarifas.Recargo(porcentaje=r.porcentaje, monto_fijo=r.monto_fijo, minimo=r.minimo)
        for r in Recargo.objects.filter(activo=True)
    }
    resultado = tarifas.calcular_cotizacion(
        zona=zona,
        servicio=servicio,
        paquete=tarifas.Paquete(Decimal(peso_kg), Decimal(largo_cm), Decimal(ancho_cm), Decimal(alto_cm)),
        tarifa=tarifas.TarifaZona(fila.precio_base, fila.precio_kg_adicional, fila.dias_habiles),
        recargos=recargos,
        recoleccion_domicilio=recoleccion_domicilio,
        valor_declarado=Decimal(valor_declarado),
    )
    resultado["origen_estado"] = origen
    resultado["destino_estado"] = destino
    return resultado


# ---------------------------------------------------------------------------
# Ciclo de vida de la transacción
# ---------------------------------------------------------------------------
def preautorizar(
    *, clave_idempotencia: str, referencia_envio, cliente_id: str, monto: Decimal, tarjeta: dict
) -> Transaccion:
    """
    Retiene fondos sin cobrarlos. Idempotente por `clave_idempotencia`: si la
    misma clave llega otra vez (reintento), se devuelve la transacción existente
    sin volver a llamar a la pasarela, salvo que el intento anterior haya
    terminado en ERROR (la pasarela no respondió).
    """
    numero = tarjeta["numero_tarjeta"]
    tiempo_agotado = None

    with transaction.atomic(using=BD):
        trans, creada = Transaccion.objects.select_for_update().get_or_create(
            clave_idempotencia=clave_idempotencia,
            defaults={
                "referencia_envio": referencia_envio,
                "cliente_id": cliente_id,
                "monto": monto,
                "estado": Transaccion.Estado.ERROR,  # se actualiza al recibir la respuesta de la pasarela
                "tarjeta_ultimos4": numero[-4:],
                "titular": tarjeta.get("titular", "")[:120],
            },
        )
        if not creada:
            if str(trans.referencia_envio) != str(referencia_envio) or trans.monto != Decimal(monto):
                raise Conflicto("La clave de idempotencia ya se usó para otra operación.")
            if trans.estado != Transaccion.Estado.ERROR:
                return trans  # respuesta idempotente

        try:
            resultado = pasarela.autorizar(numero=numero, expiracion=tarjeta["expiracion"], cvv=tarjeta["cvv"])
        except TiempoAgotado as exc:
            tiempo_agotado = exc
            trans.estado = Transaccion.Estado.ERROR
            trans.codigo_rechazo = "tiempo_agotado"
            trans.motivo_rechazo = str(exc)
        else:
            if resultado.aprobada:
                trans.estado = Transaccion.Estado.PREAUTORIZADA
                trans.codigo_autorizacion = resultado.codigo_autorizacion
                trans.codigo_rechazo = ""
                trans.motivo_rechazo = ""
            else:
                trans.estado = Transaccion.Estado.RECHAZADA
                trans.codigo_rechazo = resultado.codigo
                trans.motivo_rechazo = resultado.mensaje
        trans.save()

    if tiempo_agotado:
        # El registro en ERROR ya quedó guardado; el llamador puede reintentar con la misma clave.
        raise tiempo_agotado
    logger.info("Preautorización %s → %s (%s)", trans.id, trans.estado, trans.codigo_rechazo or "ok")
    return trans


def _bloquear(transaccion_id) -> Transaccion:
    try:
        return Transaccion.objects.select_for_update().get(id=transaccion_id)
    except Transaccion.DoesNotExist as exc:
        raise NoEncontrado("Transacción no encontrada.") from exc


def capturar(transaccion_id) -> Transaccion:
    """Cobra los fondos retenidos. Idempotente: capturar dos veces no cobra dos veces."""
    with transaction.atomic(using=BD):
        trans = _bloquear(transaccion_id)
        if trans.estado == Transaccion.Estado.CAPTURADA:
            return trans
        if trans.estado != Transaccion.Estado.PREAUTORIZADA:
            raise Conflicto(f"No se puede capturar una transacción en estado {trans.estado}.")
        trans.estado = Transaccion.Estado.CAPTURADA
        trans.capturada_en = timezone.now()
        trans.save()
    logger.info("Transacción %s capturada por %s", trans.id, trans.monto)
    return trans


def anular(transaccion_id) -> Transaccion:
    """Libera la retención sin cobrar. Idempotente."""
    with transaction.atomic(using=BD):
        trans = _bloquear(transaccion_id)
        if trans.estado in (Transaccion.Estado.ANULADA, Transaccion.Estado.RECHAZADA, Transaccion.Estado.ERROR):
            return trans  # nada que liberar
        if trans.estado != Transaccion.Estado.PREAUTORIZADA:
            raise Conflicto(f"No se puede anular una transacción en estado {trans.estado}; usa un reembolso.")
        trans.estado = Transaccion.Estado.ANULADA
        trans.anulada_en = timezone.now()
        trans.save()
    logger.info("Preautorización %s anulada", trans.id)
    return trans


def anular_por_referencia(referencia_envio) -> list[Transaccion]:
    """Anula cualquier retención activa de un envío (útil cuando el proceso se interrumpió)."""
    ids = list(
        Transaccion.objects.filter(
            referencia_envio=referencia_envio, estado=Transaccion.Estado.PREAUTORIZADA
        ).values_list("id", flat=True)
    )
    return [anular(i) for i in ids]


def reembolsar(transaccion_id) -> Transaccion:
    """
    Deja al cliente sin ningún cargo, sea cual sea el punto en que quedó el cobro:
    si estaba capturado se reembolsa; si solo estaba retenido se anula; si nunca
    se cobró no hay nada que hacer. Idempotente, por eso sirve para compensar.
    """
    with transaction.atomic(using=BD):
        trans = _bloquear(transaccion_id)
        if trans.estado == Transaccion.Estado.PREAUTORIZADA:
            trans.estado = Transaccion.Estado.ANULADA
            trans.anulada_en = timezone.now()
        elif trans.estado == Transaccion.Estado.CAPTURADA:
            trans.estado = Transaccion.Estado.REEMBOLSADA
            trans.reembolsada_en = timezone.now()
        else:
            return trans  # REEMBOLSADA, ANULADA, RECHAZADA o ERROR: no hay cargo que devolver
        trans.save()
    logger.info("Transacción %s → %s", trans.id, trans.estado)
    return trans


def obtener(transaccion_id) -> Transaccion:
    try:
        return Transaccion.objects.get(id=transaccion_id)
    except Transaccion.DoesNotExist as exc:
        raise NoEncontrado("Transacción no encontrada.") from exc
