"""
Procesador del outbox: entrega los eventos pendientes a Monitoreo y
Notificaciones. Es lo que hace que el rastreo sea EVENTUALMENTE consistente:
el cliente ve el nuevo estado cuando el procesador corre (cada pocos segundos).

Garantía: "al menos una vez". Si la entrega falla a la mitad, el mensaje se
reintenta completo; por eso Monitoreo y Notificaciones descartan eventos
repetidos usando `evento_id`.
"""

import logging

from django.db import transaction
from django.utils import timezone

from . import clientes
from .models import MensajeOutbox

BD = "gestion_detalles"
logger = logging.getLogger("logistica.outbox")


def procesar_lote(*, limite: int = 100, max_intentos: int = 10) -> dict:
    procesados = fallidos = 0
    with transaction.atomic(using=BD):
        # skip_locked: varios procesadores pueden correr en paralelo sin tomar el mismo mensaje.
        mensajes = list(
            MensajeOutbox.objects.select_for_update(skip_locked=True)
            .filter(procesado_en__isnull=True, intentos__lt=max_intentos)
            .order_by("creado_en")[:limite]
        )
        for mensaje in mensajes:
            try:
                clientes.publicar_evento_monitoreo(mensaje.payload)
                clientes.publicar_evento_notificaciones(mensaje.payload)
            except Exception as exc:  # noqa: BLE001 - un mensaje malo no debe detener a los demás
                mensaje.intentos += 1
                mensaje.ultimo_error = f"{type(exc).__name__}: {exc}"[:2000]
                mensaje.save(update_fields=["intentos", "ultimo_error"])
                fallidos += 1
                logger.warning(
                    "No se pudo entregar el evento %s (intento %s): %s", mensaje.evento_id, mensaje.intentos, exc
                )
            else:
                mensaje.procesado_en = timezone.now()
                mensaje.intentos += 1
                mensaje.ultimo_error = ""
                mensaje.save(update_fields=["procesado_en", "intentos", "ultimo_error"])
                procesados += 1
    if procesados or fallidos:
        logger.info("Outbox: %s entregados, %s con error", procesados, fallidos)
    return {"procesados": procesados, "fallidos": fallidos}


def pendientes() -> int:
    return MensajeOutbox.objects.filter(procesado_en__isnull=True).count()
