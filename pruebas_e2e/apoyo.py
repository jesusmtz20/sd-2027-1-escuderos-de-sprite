"""Utilidades para las pruebas de punta a punta: todo entra por el gateway, como un cliente real."""

import os
import time
import uuid

import requests

GATEWAY = os.environ.get("GATEWAY_URL", "http://localhost:8000").rstrip("/")

TARJETA_APROBADA = "4242424242424242"
TARJETA_FONDOS_INSUFICIENTES = "4000000000009995"
TARJETA_TIEMPO_AGOTADO = "4000000000000119"


class Api:
    """Sesión HTTP con identidad simulada (X-User-Role / X-User-Id)."""

    def __init__(self, rol: str | None = None, identificador: str | None = None):
        self.sesion = requests.Session()
        if rol:
            self.sesion.headers.update({"X-User-Role": rol, "X-User-Id": identificador})

    def get(self, ruta, **opciones):
        return self.sesion.get(f"{GATEWAY}{ruta}", timeout=30, **opciones)

    def post(self, ruta, datos=None, encabezados=None):
        return self.sesion.post(f"{GATEWAY}{ruta}", json=datos or {}, headers=encabezados or {}, timeout=70)


def cliente_nuevo() -> Api:
    """Cada prueba usa un cliente distinto para no mezclarse con datos de demos anteriores."""
    return Api("CLIENTE", f"cli-e2e-{uuid.uuid4().hex[:8]}")


def operador(estado: str = "cmx") -> Api:
    return Api("OPERADOR_SUCURSAL", f"op-{estado}-01")


def repartidor(estado: str = "cmx", numero: int = 1) -> Api:
    return Api("REPARTIDOR", f"rep-{estado}-0{numero}")


def datos_envio(*, modalidad="RECOLECCION_DOMICILIO", tarjeta=TARJETA_APROBADA) -> dict:
    return {
        "remitente": {"nombre": "Ana Torres", "email": "ana@example.com", "telefono": "5512345678"},
        "origen": {
            "calle": "Av. Insurgentes Sur",
            "numero": "1602",
            "colonia": "Crédito Constructor",
            "ciudad": "Ciudad de México",
            "estado": "CDMX",
            "codigo_postal": "03940",
        },
        "destinatario": {"nombre": "Carlos Pérez", "telefono": "9991234567"},
        "destino": {
            "calle": "Calle 60",
            "numero": "491",
            "colonia": "Centro",
            "ciudad": "Mérida",
            "estado": "YUC",
            "codigo_postal": "97000",
        },
        "paquete": {
            "peso_kg": "3.2",
            "largo_cm": "30",
            "ancho_cm": "20",
            "alto_cm": "15",
            "descripcion_contenido": "Libros",
            "valor_declarado": "0",
        },
        "servicio": "ESTANDAR",
        "modalidad": modalidad,
        "pago": {"numero_tarjeta": tarjeta, "titular": "ANA TORRES", "expiracion": "12/30", "cvv": "123"},
    }


def crear_envio(api: Api, datos: dict, *, clave: str | None = None, fallas: str | None = None):
    encabezados = {"Idempotency-Key": clave or str(uuid.uuid4())}
    if fallas:
        encabezados["X-Simular-Falla"] = fallas
    return api.post("/api/v1/envios/", datos, encabezados)


def crear_confirmado(api: Api, **opciones) -> dict:
    respuesta = crear_envio(api, datos_envio(**opciones))
    assert respuesta.status_code == 201, respuesta.text
    return respuesta.json()


def avanzar(api: Api, guia: str, estado: str, **extra):
    return api.post(f"/api/v1/operaciones/envios/{guia}/eventos/", {"estado": estado, **extra})


def transacciones_de(api: Api, envio_id: str) -> list[dict]:
    respuesta = api.get("/api/v1/cobros/transacciones/", params={"referencia_envio": envio_id})
    assert respuesta.status_code == 200, respuesta.text
    return respuesta.json()


def esperar(condicion, *, segundos: float = 30, cada: float = 0.5, descripcion: str = "la condición"):
    """Consistencia eventual: reintenta hasta que la condición se cumpla o se agote el tiempo."""
    limite = time.monotonic() + segundos
    ultimo = None
    while time.monotonic() < limite:
        ultimo = condicion()
        if ultimo:
            return ultimo
        time.sleep(cada)
    raise AssertionError(f"No se cumplió {descripcion} en {segundos} s (último valor: {ultimo!r})")
