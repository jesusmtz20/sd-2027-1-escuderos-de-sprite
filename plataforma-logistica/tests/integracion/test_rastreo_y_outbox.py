"""Consistencia eventual del rastreo: outbox, reintentos, duplicados y desorden."""

import json
import uuid
from datetime import timedelta

import pytest
from django.utils import timezone

from apps.common import fallas
from apps.gestion_detalles.models import MensajeOutbox
from apps.monitoreo import interfaz as interfaz_monitoreo
from apps.monitoreo.models import EventoRastreo, Rastreo
from apps.notificaciones import interfaz as interfaz_notificaciones
from apps.notificaciones.models import Notificacion

from .utilidades import avanzar, crear_envio_confirmado, procesar_outbox

pytestmark = pytest.mark.django_db(databases="__all__")


def test_el_rastreo_aparece_cuando_se_procesa_el_outbox(cliente, anonimo):
    guia = crear_envio_confirmado(cliente)

    # Gestión ya lo tiene, pero Monitoreo aún no: consistencia eventual
    assert anonimo.get(f"/api/v1/monitoreo/{guia}/").status_code == 404
    assert MensajeOutbox.objects.filter(procesado_en__isnull=True).count() == 1

    procesar_outbox()

    respuesta = anonimo.get(f"/api/v1/monitoreo/{guia}/")
    assert respuesta.status_code == 200
    assert respuesta.json()["estado"] == "CONFIRMADO"
    assert respuesta.json()["origen"] == "Ciudad de México, Ciudad de México"
    assert not MensajeOutbox.objects.filter(procesado_en__isnull=True).exists()


def test_el_rastreo_publico_no_expone_datos_internos_ni_personales(cliente, como, anonimo):
    guia = crear_envio_confirmado(cliente)
    avanzar(como("OPERADOR_SUCURSAL", "op-cmx-01"), guia, "RECOLECCION_ASIGNADA", repartidor_id="rep-cmx-01")
    procesar_outbox()

    texto = json.dumps(anonimo.get(f"/api/v1/monitoreo/{guia}/").json(), ensure_ascii=False)

    for dato_privado in ("rep-cmx-01", "op-cmx-01", "Ana Torres", "ana@example.com", "5512345678", "Insurgentes"):
        assert dato_privado not in texto


def test_si_monitoreo_cae_el_evento_espera_y_se_reintenta(cliente, anonimo):
    guia = crear_envio_confirmado(cliente)

    with fallas.simular("monitoreo"):
        procesar_outbox()
    mensaje = MensajeOutbox.objects.get()
    assert mensaje.procesado_en is None and mensaje.intentos == 1
    assert "Monitoreo" in mensaje.ultimo_error
    assert anonimo.get(f"/api/v1/monitoreo/{guia}/").status_code == 404

    procesar_outbox()  # Monitoreo se recuperó

    mensaje.refresh_from_db()
    assert mensaje.procesado_en is not None
    assert anonimo.get(f"/api/v1/monitoreo/{guia}/").json()["estado"] == "CONFIRMADO"


def test_un_evento_repetido_no_se_aplica_dos_veces(cliente, como):
    guia = crear_envio_confirmado(cliente)
    avanzar(como("OPERADOR_SUCURSAL", "op-cmx-01"), guia, "RECOLECCION_ASIGNADA", repartidor_id="rep-cmx-01")
    payload = MensajeOutbox.objects.get(payload__estado="RECOLECCION_ASIGNADA").payload

    assert interfaz_monitoreo.aplicar_evento(payload) is True
    assert interfaz_monitoreo.aplicar_evento(payload) is False
    assert EventoRastreo.objects.filter(evento_id=payload["evento_id"]).count() == 1

    assert interfaz_notificaciones.procesar_evento_operativo(payload) == 1
    assert interfaz_notificaciones.procesar_evento_operativo(payload) == 0
    assert Notificacion.objects.filter(guia=guia, tipo="RECOLECCION_ASIGNADA").count() == 1


def test_eventos_desordenados_no_retroceden_el_estado():
    ahora = timezone.now()
    base = {
        "tipo": "ESTADO_ENVIO_CAMBIADO",
        "guia": "MX-CMX-YUC-2026-ABCDEFGH",
        "envio_id": str(uuid.uuid4()),
        "modalidad": "RECOLECCION_DOMICILIO",
        "servicio": "ESTANDAR",
        "origen": {"estado": "CMX", "ciudad": "Ciudad de México"},
        "destino": {"estado": "YUC", "ciudad": "Mérida"},
        "ubicacion": None,
        "tipo_incidencia": "",
        "recibido_por": "",
        "region": "CENTRO",
    }
    reciente = {**base, "evento_id": str(uuid.uuid4()), "estado": "EN_TRANSITO", "ocurrido_en": ahora.isoformat()}
    viejo = {
        **base,
        "evento_id": str(uuid.uuid4()),
        "estado": "RECIBIDO_EN_SUCURSAL",
        "ocurrido_en": (ahora - timedelta(minutes=30)).isoformat(),
    }

    interfaz_monitoreo.aplicar_evento(reciente)
    interfaz_monitoreo.aplicar_evento(viejo)  # llega tarde

    rastreo = Rastreo.objects.get(guia=base["guia"])
    assert rastreo.estado_actual == "EN_TRANSITO"
    assert [e.estado for e in rastreo.eventos.all()] == ["RECIBIDO_EN_SUCURSAL", "EN_TRANSITO"]


def test_guia_inexistente(anonimo):
    respuesta = anonimo.get("/api/v1/monitoreo/MX-CMX-YUC-2026-NOEXISTE/")

    assert respuesta.status_code == 404
    assert "unos minutos" in respuesta.json()["mensaje"]
