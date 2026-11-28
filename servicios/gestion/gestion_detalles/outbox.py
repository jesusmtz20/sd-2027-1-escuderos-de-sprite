"""
Procesador del outbox: entrega los eventos pendientes a Monitoreo y
Notificaciones por HTTP. Es lo que hace que el rastreo sea EVENTUALMENTE
consistente: el cliente ve el nuevo estado cuando el procesador corre (cada
pocos segundos), no en el mismo instante.

  - Entrega "al menos una vez": si algo falla, el mensaje se reintenta.
    Monitoreo y Notificaciones descartan repetidos usando `evento_id`.
  - Cada destino se registra por separado: si Notificaciones está caído,
    Monitoreo igual recibe el evento y solo se reintenta lo que falta.
  - Reintentos con espera creciente (5 s, 10 s, 20 s… hasta 60 s): un servicio
    caído no se bombardea, y al volver se pone al día solo.
  - select_for_update(skip_locked=True): pueden correr varios procesadores en
    paralelo sin tomar el mismo mensaje.
"""

import logging
from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from . import clientes
from .models import MensajeOutbox

logger = logging.getLogger("logistica.outbox")

ESPERA_BASE_S = 5
ESPERA_MAXIMA_S = 60

PUBLICADORES = {
    "monitoreo": lambda payload: clientes.publicar_evento_monitoreo(payload),
    "notificaciones": lambda payload: clientes.publicar_evento_notificaciones(payload),
}


def espera_para(intentos: int) -> timedelta:
    return timedelta(seconds=min(ESPERA_MAXIMA_S, ESPERA_BASE_S * 2 ** max(intentos - 1, 0)))


def procesar_lote(*, limite: int = 20, ahora=None) -> dict:
    ahora = ahora or timezone.now()
    procesados = fallidos = 0
    with transaction.atomic():
        mensajes = list(
            MensajeOutbox.objects.select_for_update(skip_locked=True)
            .filter(procesado_en__isnull=True)
            .filter(Q(proximo_intento_en__lte=ahora))
            .order_by("creado_en")[:limite]
        )
        for mensaje in mensajes:
            errores = []
            for destino in mensaje.destinos_pendientes:
                try:
                    PUBLICADORES[destino](mensaje.payload)
                except Exception as exc:  # noqa: BLE001 - un destino caído no detiene a los demás
                    errores.append(f"{destino}: {exc}")
                else:
                    mensaje.entregado_a = [*mensaje.entregado_a, destino]

            mensaje.intentos += 1
            if errores:
                mensaje.ultimo_error = " | ".join(errores)[:2000]
                mensaje.proximo_intento_en = ahora + espera_para(mensaje.intentos)
                fallidos += 1
                logger.warning(
                    "Evento %s (%s) sin entregar, intento %s: %s",
                    mensaje.evento_id,
                    mensaje.payload.get("guia"),
                    mensaje.intentos,
                    mensaje.ultimo_error,
                )
            else:
                mensaje.ultimo_error = ""
                mensaje.procesado_en = ahora
                procesados += 1
            mensaje.save(
                update_fields=["entregado_a", "intentos", "ultimo_error", "proximo_intento_en", "procesado_en"]
            )

    if procesados or fallidos:
        logger.info("Outbox: %s entregados, %s pendientes de reintento", procesados, fallidos)
    return {"procesados": procesados, "fallidos": fallidos}


def resumen() -> dict:
    pendientes = MensajeOutbox.objects.filter(procesado_en__isnull=True)
    return {
        "pendientes": pendientes.count(),
        "sin_monitoreo": sum(1 for m in pendientes if "monitoreo" not in m.entregado_a),
        "sin_notificaciones": sum(1 for m in pendientes if "notificaciones" not in m.entregado_a),
    }
