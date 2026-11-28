"""
Cliente HTTP entre servicios (sin Django, solo `requests`).

Aquí vive lo que hace que una llamada por la red se comporte bien:
  - TIMEOUTS de conexión y de lectura: nunca se espera indefinidamente.
  - Traducción de errores: red caída o 5xx → ServicioNoDisponible (se puede
    reintentar); 4xx → el mismo error de dominio que lanzó el otro servicio.
  - Propaga X-Request-Id (trazabilidad) y X-Simular-Falla (demos).
  - Autentica la llamada con X-Token-Interno.

El descubrimiento de servicios lo hace el DNS de Docker: `http://cobros:8000`
resuelve a las réplicas vivas de Cobros.
"""

import json
import logging
import uuid
from datetime import date, datetime
from decimal import Decimal

import requests

from . import contexto, fallas
from .errores import ErrorDeDominio, ServicioNoDisponible, TiempoAgotado, por_codigo

logger = logging.getLogger("logistica.http")

ENCABEZADO_TOKEN = "X-Token-Interno"
ENCABEZADO_REQUEST_ID = "X-Request-Id"
ENCABEZADO_FALLAS = "X-Simular-Falla"


class _Codificador(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, Decimal):
            return str(o)  # el dinero viaja como texto: nunca como float
        if isinstance(o, uuid.UUID):
            return str(o)
        if isinstance(o, (datetime, date)):
            return o.isoformat()
        return super().default(o)


def a_json(datos) -> str:
    return json.dumps(datos, cls=_Codificador, ensure_ascii=False)


class ClienteServicio:
    def __init__(
        self,
        nombre: str,
        url_base: str,
        *,
        token: str,
        timeout_conexion_s: float = 1.0,
        timeout_lectura_s: float = 5.0,
        sesion: requests.Session | None = None,
    ):
        self.nombre = nombre
        self.url_base = url_base.rstrip("/")
        self.token = token
        self.timeout = (timeout_conexion_s, timeout_lectura_s)
        self.sesion = sesion or requests.Session()

    def _encabezados(self) -> dict:
        encabezados = {
            "Content-Type": "application/json",
            ENCABEZADO_TOKEN: self.token,
            ENCABEZADO_REQUEST_ID: contexto.request_id_actual(),
        }
        if activas := fallas.activas():
            encabezados[ENCABEZADO_FALLAS] = ",".join(sorted(activas))
        return encabezados

    def llamar(self, metodo: str, ruta: str, *, datos=None, params=None, none_si_404: bool = False):
        url = f"{self.url_base}{ruta}"
        try:
            respuesta = self.sesion.request(
                metodo,
                url,
                data=a_json(datos).encode("utf-8") if datos is not None else None,
                params=params,
                headers=self._encabezados(),
                timeout=self.timeout,
            )
        except requests.Timeout as exc:
            logger.warning("%s no respondió a tiempo: %s %s", self.nombre, metodo, ruta)
            raise TiempoAgotado(f"{self.nombre} no respondió a tiempo.") from exc
        except requests.RequestException as exc:
            logger.warning("%s no está disponible: %s %s (%s)", self.nombre, metodo, ruta, type(exc).__name__)
            raise ServicioNoDisponible(f"{self.nombre} no está disponible.") from exc

        if respuesta.status_code == 204:
            return None
        try:
            cuerpo = respuesta.json()
        except ValueError:
            cuerpo = None

        if respuesta.ok:
            return cuerpo

        codigo = cuerpo.get("error", "") if isinstance(cuerpo, dict) else ""
        mensaje = cuerpo.get("mensaje", "") if isinstance(cuerpo, dict) else ""
        if respuesta.status_code == 404 and none_si_404 and codigo in ("", "no_encontrado"):
            return None

        clase = por_codigo(codigo, respuesta.status_code)
        if respuesta.status_code >= 500 and not issubclass(clase, ServicioNoDisponible):
            clase = ServicioNoDisponible
        raise clase(
            mensaje or f"{self.nombre} respondió {respuesta.status_code}.",
            detalles=cuerpo.get("detalles") if isinstance(cuerpo, dict) else None,
        )

    def get(self, ruta: str, **opciones):
        return self.llamar("GET", ruta, **opciones)

    def post(self, ruta: str, datos=None, **opciones):
        return self.llamar("POST", ruta, datos=datos if datos is not None else {}, **opciones)


__all__ = ["ClienteServicio", "ErrorDeDominio", "a_json"]
