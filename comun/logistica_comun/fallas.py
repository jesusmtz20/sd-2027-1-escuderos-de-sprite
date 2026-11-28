"""
Inyección de fallas para demostrar el manejo de errores.

Un punto de falla activo hace que la operación correspondiente responda 503,
como si ese servicio estuviera caído. Se activa con el encabezado
`X-Simular-Falla: gestion.registrar` (solo si PERMITIR_INYECCION_FALLAS=True).

El encabezado VIAJA con la petición: Registro lo recibe y lo reenvía en sus
llamadas a Cobros, Gestión y Notificaciones; cada servicio revisa solo los
puntos que le corresponden. Para fallas reales, apaga el contenedor
(`docker compose stop ...`): ver scripts/demo_fallas.py.
"""

import contextvars
from contextlib import contextmanager

from .errores import ServicioNoDisponible

PUNTOS_DISPONIBLES = {
    "cobros.preautorizar": "Cobros no responde al preautorizar",
    "cobros.capturar": "Cobros no responde al capturar",
    "cobros.anular": "Cobros no responde al anular",
    "cobros.reembolsar": "Cobros no responde al reembolsar",
    "gestion.registrar": "Gestión de detalles no puede guardar el envío",
    "gestion.cancelar": "Gestión de detalles no responde al cancelar",
    "monitoreo": "Monitoreo no puede aplicar eventos",
    "notificaciones": "Notificaciones no puede enviar mensajes",
}

_activas: contextvars.ContextVar[frozenset] = contextvars.ContextVar("fallas_simuladas", default=frozenset())


def desconocidos(puntos) -> list[str]:
    return sorted(set(puntos) - PUNTOS_DISPONIBLES.keys())


def activas() -> frozenset:
    return _activas.get()


@contextmanager
def simular(*puntos: str):
    if faltan := desconocidos(puntos):
        raise ValueError(f"Puntos de falla desconocidos: {faltan}")
    token = _activas.set(_activas.get() | frozenset(puntos))
    try:
        yield
    finally:
        _activas.reset(token)


def verificar(punto: str) -> None:
    """Lanza ServicioNoDisponible si la falla `punto` está activa."""
    if punto in _activas.get():
        raise ServicioNoDisponible(f"Falla simulada: {PUNTOS_DISPONIBLES[punto]}.")
