"""Propiedades del sistema distribuido: gateway, balanceo, trazabilidad, aislamiento de lo interno."""

import pytest

from apoyo import Api, cliente_nuevo, crear_envio, datos_envio

SERVICIOS = ["registro", "cobros", "gestion", "monitoreo", "notificaciones"]


@pytest.mark.parametrize("servicio", SERVICIOS)
def test_cada_servicio_responde_por_el_gateway(servicio):
    respuesta = Api().get(f"/salud/{servicio}/")

    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.json() == {**respuesta.json(), "servicio": servicio, "base": "ok"}


@pytest.mark.parametrize("ruta", ["/api/v1/cobros/tarifas/", "/api/v1/operaciones/sucursales/"])
def test_el_gateway_balancea_entre_replicas(ruta):
    instancias = {Api().get(ruta).headers["X-Instancia"] for _ in range(12)}

    assert len(instancias) >= 2, f"Se esperaban 2 réplicas atendiendo, solo respondió {instancias}"


def test_cada_peticion_lleva_un_request_id_para_seguirla_en_los_logs():
    respuesta = Api().get("/api/v1/cobros/tarifas/")

    assert len(respuesta.headers["X-Request-Id"]) == 32
    assert respuesta.headers["X-Servicio"] == "cobros"


@pytest.mark.parametrize(
    "ruta",
    ["/interno/eventos/", "/interno/transacciones/preautorizar/", "/api/v1/cobros/../../interno/cotizaciones/"],
)
def test_las_rutas_internas_no_son_alcanzables_desde_fuera(ruta):
    assert Api().get(ruta).status_code == 404


def test_sin_identidad_responde_401():
    assert crear_envio(Api(), datos_envio()).status_code == 401


def test_un_cliente_no_ve_lo_de_otro():
    cliente = cliente_nuevo()
    guia = crear_envio(cliente, datos_envio()).json()["guia"]
    intruso = cliente_nuevo()

    assert intruso.get(f"/api/v1/envios/{guia}/").status_code == 404
    assert intruso.get("/api/v1/notificaciones/", params={"guia": guia}).json() == []


def test_punto_de_falla_desconocido():
    respuesta = crear_envio(cliente_nuevo(), datos_envio(), fallas="inventado")

    assert respuesta.status_code == 400
    assert "puntos_disponibles" in respuesta.json()["detalles"]


@pytest.mark.parametrize("prefijo", ["envios", "cobros", "operaciones", "monitoreo", "notificaciones"])
def test_cada_servicio_publica_su_documentacion(prefijo):
    respuesta = Api().get(f"/api/v1/{prefijo}/esquema/", headers={"Accept": "application/vnd.oai.openapi+json"})

    assert respuesta.status_code == 200
    rutas = respuesta.json()["paths"]
    assert rutas and all(r.startswith(f"/api/v1/{prefijo}/") for r in rutas)  # nunca expone /interno/


def test_swagger_unificado():
    assert "swagger-ui" in Api().get("/api/docs/").text
