import logging

from django.db import IntegrityError, transaction
from django.utils.dateparse import parse_datetime

from apps.common.errores import NoEncontrado

from . import presentacion
from .models import EventoRastreo, Rastreo

BD = "monitoreo"
logger = logging.getLogger("logistica.monitoreo")


def aplicar_evento(payload: dict) -> bool:
    """
    Proyecta un evento de Gestión sobre el rastreo. Devuelve False si el evento
    ya se había aplicado (entrega repetida del outbox).

    Los eventos pueden llegar desordenados: el estado actual solo avanza si el
    evento es más reciente que el último aplicado; los anteriores solo se
    agregan al historial.
    """
    ocurrido_en = parse_datetime(payload["ocurrido_en"])
    try:
        with transaction.atomic(using=BD):
            if EventoRastreo.objects.filter(evento_id=payload["evento_id"]).exists():
                return False

            rastreo, _ = Rastreo.objects.select_for_update().get_or_create(
                guia=payload["guia"],
                defaults={
                    "estado_actual": payload["estado"],
                    "modalidad": payload["modalidad"],
                    "servicio": payload["servicio"],
                    "origen_estado": payload["origen"]["estado"],
                    "origen_ciudad": payload["origen"]["ciudad"],
                    "destino_estado": payload["destino"]["estado"],
                    "destino_ciudad": payload["destino"]["ciudad"],
                    "region": payload.get("region", ""),
                    "ultimo_evento_en": ocurrido_en,
                },
            )
            EventoRastreo.objects.create(
                evento_id=payload["evento_id"],
                rastreo=rastreo,
                estado=payload["estado"],
                descripcion_publica=presentacion.descripcion_publica(
                    payload["estado"],
                    modalidad=payload.get("modalidad", ""),
                    tipo_incidencia=payload.get("tipo_incidencia", ""),
                    recibido_por=payload.get("recibido_por", ""),
                ),
                ubicacion=presentacion.texto_ubicacion(payload.get("ubicacion")),
                ocurrido_en=ocurrido_en,
            )
            if ocurrido_en >= rastreo.ultimo_evento_en:
                rastreo.estado_actual = payload["estado"]
                rastreo.ultimo_evento_en = ocurrido_en
                if payload["estado"] == "ENTREGADO":
                    rastreo.entregado_en = ocurrido_en
                rastreo.save()
    except IntegrityError:
        # Otro proceso aplicó el mismo evento al mismo tiempo.
        return False
    return True


def consultar(guia: str) -> Rastreo:
    rastreo = Rastreo.objects.filter(guia=guia.strip().upper()).first()
    if rastreo is None:
        raise NoEncontrado(
            "No encontramos esa guía. Si acabas de generarla, el rastreo puede tardar unos minutos en aparecer."
        )
    return rastreo
