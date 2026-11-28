"""
Contexto de la petición en curso (sin Django).

`X-Request-Id` lo genera el gateway para cada petición. Cada servicio lo guarda
aquí, lo escribe en sus logs y lo reenvía en las llamadas a otros servicios.
Con `docker compose logs | grep <id>` se ve el recorrido completo de una
petición por todo el sistema.
"""

import contextvars
import logging
import uuid

_request_id: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")


def request_id_actual() -> str:
    return _request_id.get()


def fijar_request_id(valor: str | None):
    """Devuelve un token para restaurar el valor anterior con `restaurar`."""
    return _request_id.set(valor or f"local-{uuid.uuid4().hex[:12]}")


def restaurar(token) -> None:
    _request_id.reset(token)


class FiltroRequestId(logging.Filter):
    """Agrega %(request_id)s a cada línea de log."""

    def filter(self, record):
        record.request_id = request_id_actual()
        return True
