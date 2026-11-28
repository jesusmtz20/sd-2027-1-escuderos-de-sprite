"""API interna de Registro: solo otros servicios, con X-Token-Interno."""

import uuid

import pytest

from .test_saga import crear

pytestmark = pytest.mark.django_db


def test_datos_logisticos_para_gestion(cliente, interno, sistema):
    guia = crear(cliente).json()["guia"]

    respuesta = interno.get(f"/interno/envios/{guia}/datos-logisticos/")

    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert "Insurgentes" in datos["recoleccion"]["direccion"]
    assert datos["entrega"]["contacto"] == "Carlos Pérez"


@pytest.mark.parametrize(
    "encabezados",
    [{}, {"HTTP_X_TOKEN_INTERNO": "falso"}, {"HTTP_X_USER_ROLE": "OPERADOR_SUCURSAL", "HTTP_X_USER_ID": "op-cmx-01"}],
)
def test_sin_token_interno_no_entra(anonimo, encabezados):
    respuesta = anonimo.get(
        f"/interno/envios/MX-CMX-YUC-2026-{uuid.uuid4().hex[:8].upper()}/datos-logisticos/", **encabezados
    )

    assert respuesta.status_code == 401


def test_guia_inexistente(interno):
    assert interno.get("/interno/envios/MX-CMX-YUC-2026-NOEXISTE/datos-logisticos/").status_code == 404
