"""Monitoreo: proyección de eventos (idempotente y tolerante al desorden) y rastreo público."""

import json
import uuid
from datetime import timedelta

import pytest
from django.utils import timezone

from monitoreo.models import EventoRastreo, Rastreo

pytestmark = pytest.mark.django_db

GUIA = "MX-CMX-YUC-2026-ABCDEFGH"


def evento(estado: str, *, minutos_atras: int = 0, **extra) -> dict:
    return {
        "evento_id": str(uuid.uuid4()),
        "tipo": "ESTADO_ENVIO_CAMBIADO",
        "guia": GUIA,
        "envio_id": str(uuid.uuid4()),
        "estado": estado,
        "modalidad": "RECOLECCION_DOMICILIO",
        "servicio": "ESTANDAR",
        "origen": {"estado": "CMX", "ciudad": "Ciudad de México"},
        "destino": {"estado": "YUC", "ciudad": "Mérida"},
        "ubicacion": {
            "ciudad": "Ciudad de México",
            "estado": "Ciudad de México",
            "sucursal": "Sucursal Ciudad de México",
        },
        "tipo_incidencia": "",
        "recibido_por": "",
        "region": "CENTRO",
        "ocurrido_en": (timezone.now() - timedelta(minutes=minutos_atras)).isoformat(),
        **extra,
    }


def enviar(interno, payload, **encabezados):
    return interno.post("/interno/eventos/", payload, format="json", **encabezados)


def test_el_evento_crea_el_rastreo(interno, anonimo):
    assert enviar(interno, evento("CONFIRMADO")).json() == {"aplicado": True}

    rastreo = anonimo.get(f"/api/v1/monitoreo/{GUIA}/").json()
    assert rastreo["estado"] == "CONFIRMADO"
    assert rastreo["destino"] == "Mérida, Yucatán"
    assert len(rastreo["historial"]) == 1


def test_evento_repetido_no_se_aplica_dos_veces(interno):
    payload = evento("CONFIRMADO")

    assert enviar(interno, payload).json() == {"aplicado": True}
    assert enviar(interno, payload).json() == {"aplicado": False}
    assert EventoRastreo.objects.count() == 1


def test_eventos_desordenados_no_retroceden_el_estado(interno):
    enviar(interno, evento("EN_TRANSITO"))
    enviar(interno, evento("RECIBIDO_EN_SUCURSAL", minutos_atras=30))  # llega tarde

    rastreo = Rastreo.objects.get(guia=GUIA)
    assert rastreo.estado_actual == "EN_TRANSITO"
    assert [e.estado for e in rastreo.eventos.all()] == ["RECIBIDO_EN_SUCURSAL", "EN_TRANSITO"]


def test_entrega_registra_quien_recibio(interno, anonimo):
    enviar(interno, evento("ENTREGADO", recibido_por="Carlos Pérez"))

    rastreo = anonimo.get(f"/api/v1/monitoreo/{GUIA}/").json()
    assert rastreo["entregado_en"] is not None
    assert "Carlos Pérez" in rastreo["historial"][-1]["descripcion"]


def test_el_rastreo_publico_no_expone_datos_internos(interno, anonimo):
    enviar(interno, evento("RECOLECCION_ASIGNADA"))

    texto = json.dumps(anonimo.get(f"/api/v1/monitoreo/{GUIA}/").json(), ensure_ascii=False)

    assert "envio_id" not in texto and "region" not in texto


def test_guia_aun_no_disponible(anonimo):
    respuesta = anonimo.get("/api/v1/monitoreo/MX-CMX-YUC-2026-NOEXISTE/")

    assert respuesta.status_code == 404
    assert "unos minutos" in respuesta.json()["mensaje"]


def test_evento_incompleto(interno):
    assert enviar(interno, {"guia": GUIA}).status_code == 400


def test_falla_simulada(interno):
    assert enviar(interno, evento("CONFIRMADO"), HTTP_X_SIMULAR_FALLA="monitoreo").status_code == 503
    assert not Rastreo.objects.exists()


def test_la_api_interna_exige_token(anonimo):
    assert enviar(anonimo, evento("CONFIRMADO")).status_code == 401
