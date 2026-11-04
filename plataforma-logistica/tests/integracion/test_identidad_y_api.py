"""Identidad por encabezados, permisos por rol y endpoints públicos."""

import pytest

from .utilidades import crear_envio, crear_envio_confirmado, datos_envio

pytestmark = pytest.mark.django_db(databases="__all__")


def test_sin_encabezados_responde_401(anonimo):
    assert crear_envio(anonimo, datos_envio()).status_code == 401


@pytest.mark.parametrize(
    "encabezados",
    [
        {"HTTP_X_USER_ROLE": "CLIENTE"},  # falta el ID
        {"HTTP_X_USER_ID": "cli-1"},  # falta el rol
        {"HTTP_X_USER_ROLE": "ADMIN", "HTTP_X_USER_ID": "cli-1"},  # rol inexistente
        {"HTTP_X_USER_ROLE": "CLIENTE", "HTTP_X_USER_ID": "cli 1; DROP"},  # ID con caracteres inválidos
    ],
)
def test_encabezados_incompletos_o_invalidos_responden_401(anonimo, encabezados):
    assert anonimo.get("/api/v1/envios/", **encabezados).status_code == 401


def test_el_rol_se_acepta_en_minusculas(como):
    assert como("cliente", "cli-1").get("/api/v1/envios/").status_code == 200


def test_personal_operativo_no_puede_crear_envios(como):
    assert crear_envio(como("OPERADOR_SUCURSAL", "op-cmx-01"), datos_envio()).status_code == 403


def test_un_cliente_no_ve_envios_de_otro(cliente, como):
    guia = crear_envio_confirmado(cliente)
    intruso = como("CLIENTE", "cli-intruso")

    assert intruso.get(f"/api/v1/envios/{guia}/").status_code == 404
    assert intruso.get("/api/v1/envios/").json() == []
    assert intruso.get("/api/v1/cobros/transacciones/").json() == []
    assert intruso.get("/api/v1/notificaciones/", {"guia": guia}).json() == []


def test_el_cliente_consulta_su_envio_por_guia_o_por_id(cliente):
    guia = crear_envio_confirmado(cliente)
    por_guia = cliente.get(f"/api/v1/envios/{guia}/").json()

    assert cliente.get(f"/api/v1/envios/{por_guia['id']}/").json()["guia"] == guia
    assert cliente.get("/api/v1/envios/", {"estado": "CONFIRMADO"}).json()[0]["guia"] == guia


def test_cotizacion_publica(anonimo):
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


def test_sucursales_y_tarifas_publicas(anonimo):
    assert len(anonimo.get("/api/v1/operaciones/sucursales/").json()) == 32
    assert len(anonimo.get("/api/v1/cobros/tarifas/").json()["tarifas"]) == 8


def test_punto_de_falla_desconocido(cliente):
    respuesta = crear_envio(cliente, datos_envio(), HTTP_X_SIMULAR_FALLA="inventado")

    assert respuesta.status_code == 400
    assert "puntos_disponibles" in respuesta.json()["detalles"]


def test_salud(anonimo):
    respuesta = anonimo.get("/salud/")

    assert respuesta.status_code == 200
    assert set(respuesta.json()["bases"]) == {
        "default",
        "registro",
        "cobros",
        "gestion_detalles",
        "monitoreo",
        "notificaciones",
    }


def test_documentacion_openapi_se_genera(anonimo):
    respuesta = anonimo.get("/api/esquema/", HTTP_ACCEPT="application/vnd.oai.openapi+json")

    assert respuesta.status_code == 200
    esquema = respuesta.json()
    assert "/api/v1/envios/" in esquema["paths"]
    assert {"RolUsuario", "IdUsuario"} <= set(esquema["components"]["securitySchemes"])
