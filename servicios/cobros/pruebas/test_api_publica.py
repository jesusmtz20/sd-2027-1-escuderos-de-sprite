"""API pública de Cobros: cotizar, tarifas y consulta de transacciones."""

import pytest

from .test_transacciones import preautorizar

pytestmark = pytest.mark.django_db


def test_cotizacion_publica_sin_identificarse(anonimo):
    respuesta = anonimo.post(
        "/api/v1/cobros/cotizaciones/",
        {
            "origen_estado": "CDMX",
            "destino_estado": "Yucatán",
            "peso_kg": "3.2",
            "largo_cm": "30",
            "ancho_cm": "20",
            "alto_cm": "15",
            "servicio": "ESTANDAR",
            "recoleccion_domicilio": True,
        },
        format="json",
    )

    assert respuesta.status_code == 200, respuesta.json()
    assert respuesta.json()["total"] == "415.57"
    assert respuesta.json()["zona"] == 3


def test_paquete_fuera_de_limites(anonimo):
    respuesta = anonimo.post(
        "/api/v1/cobros/cotizaciones/",
        {
            "origen_estado": "CMX",
            "destino_estado": "YUC",
            "peso_kg": "80",
            "largo_cm": "30",
            "ancho_cm": "20",
            "alto_cm": "15",
        },
        format="json",
    )

    assert respuesta.status_code == 400
    assert "peso_kg" in respuesta.json()["detalles"]


def test_tarifas(anonimo):
    cuerpo = anonimo.get("/api/v1/cobros/tarifas/").json()

    assert len(cuerpo["tarifas"]) == 8
    assert {r["codigo"] for r in cuerpo["recargos"]} == {"COMBUSTIBLE", "RECOLECCION_DOMICILIO", "SEGURO"}


def test_cada_cliente_ve_solo_sus_transacciones(interno, cliente, como):
    preautorizar(interno)  # pertenece a cli-102

    assert len(cliente.get("/api/v1/cobros/transacciones/").json()) == 1
    assert como("CLIENTE", "cli-otro").get("/api/v1/cobros/transacciones/").json() == []
    assert len(como("OPERADOR_SUCURSAL", "op-cmx-01").get("/api/v1/cobros/transacciones/").json()) == 1


def test_transacciones_requieren_identidad(anonimo):
    assert anonimo.get("/api/v1/cobros/transacciones/").status_code == 401
