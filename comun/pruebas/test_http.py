"""
Cliente HTTP entre servicios, probado contra un servidor HTTP real local.

Verifica lo que importa en un sistema distribuido: timeouts, servicio caído,
errores 4xx/5xx traducidos a errores de dominio, y propagación de encabezados.
"""

import json
import threading
import time
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from logistica_comun import contexto, fallas
from logistica_comun.errores import (
    DatosInvalidos,
    NoEncontrado,
    ServicioNoDisponible,
    TiempoAgotado,
    TransicionNoPermitida,
)
from logistica_comun.http import ClienteServicio

RESPUESTAS = {
    "/ok/": (200, {"total": "415.57"}),
    "/conflicto/": (409, {"error": "transicion_no_permitida", "mensaje": "Ya fue recolectado."}),
    "/invalido/": (400, {"error": "datos_invalidos", "mensaje": "Peso inválido.", "detalles": {"peso_kg": "x"}}),
    "/no-existe/": (404, {"error": "no_encontrado", "mensaje": "No existe."}),
    "/caido/": (503, {"error": "servicio_no_disponible", "mensaje": "Base caída."}),
    "/error-raro/": (500, None),
}


class _Manejador(BaseHTTPRequestHandler):
    recibidos: list = []

    def _responder(self):
        largo = int(self.headers.get("Content-Length") or 0)
        cuerpo = self.rfile.read(largo).decode() if largo else ""
        _Manejador.recibidos.append({"ruta": self.path, "encabezados": dict(self.headers), "cuerpo": cuerpo})
        if self.path == "/lento/":
            time.sleep(1.0)
        estado, datos = RESPUESTAS.get(self.path, (200, {}))
        texto = json.dumps(datos).encode() if datos is not None else b"<html>error</html>"
        self.send_response(estado)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(texto)))
        self.end_headers()
        self.wfile.write(texto)

    do_GET = _responder
    do_POST = _responder

    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def servidor():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Manejador)
    hilo = threading.Thread(target=httpd.serve_forever, daemon=True)
    hilo.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


@pytest.fixture
def api(servidor):
    _Manejador.recibidos.clear()
    return ClienteServicio("Cobros", servidor, token="secreto", timeout_conexion_s=0.5, timeout_lectura_s=0.3)


def test_respuesta_correcta(api):
    assert api.post("/ok/", {"monto": Decimal("415.57")}) == {"total": "415.57"}
    enviado = _Manejador.recibidos[-1]
    assert json.loads(enviado["cuerpo"]) == {"monto": "415.57"}  # el dinero viaja como texto, nunca como float
    assert enviado["encabezados"]["X-Token-Interno"] == "secreto"


@pytest.mark.parametrize(
    "ruta, error",
    [
        ("/conflicto/", TransicionNoPermitida),
        ("/invalido/", DatosInvalidos),
        ("/no-existe/", NoEncontrado),
        ("/caido/", ServicioNoDisponible),
        ("/error-raro/", ServicioNoDisponible),
    ],
)
def test_los_errores_del_otro_servicio_se_traducen(api, ruta, error):
    with pytest.raises(error) as info:
        api.get(ruta)
    assert type(info.value) is error


def test_el_mensaje_y_los_detalles_viajan(api):
    with pytest.raises(DatosInvalidos) as info:
        api.post("/invalido/")
    assert info.value.mensaje == "Peso inválido."
    assert info.value.detalles == {"peso_kg": "x"}


def test_404_opcional_como_none(api):
    assert api.get("/no-existe/", none_si_404=True) is None


def test_timeout_de_lectura(api):
    inicio = time.monotonic()
    with pytest.raises(TiempoAgotado):
        api.get("/lento/")
    assert time.monotonic() - inicio < 0.9  # no esperó el segundo completo del servidor


def test_servicio_apagado():
    apagado = ClienteServicio("Gestión", "http://127.0.0.1:9", token="x", timeout_conexion_s=0.5)
    with pytest.raises(ServicioNoDisponible) as info:
        apagado.get("/interno/envios/")
    assert "Gestión no está disponible" in info.value.mensaje
    assert not isinstance(info.value, TiempoAgotado)


def test_propaga_request_id_y_fallas_simuladas(api):
    token = contexto.fijar_request_id("abc123")
    try:
        with fallas.simular("gestion.registrar", "cobros.capturar"):
            api.get("/ok/")
    finally:
        contexto.restaurar(token)
    encabezados = _Manejador.recibidos[-1]["encabezados"]
    assert encabezados["X-Request-Id"] == "abc123"
    assert encabezados["X-Simular-Falla"] == "cobros.capturar,gestion.registrar"


def test_sin_fallas_no_se_manda_el_encabezado(api):
    api.get("/ok/")
    assert "X-Simular-Falla" not in _Manejador.recibidos[-1]["encabezados"]
