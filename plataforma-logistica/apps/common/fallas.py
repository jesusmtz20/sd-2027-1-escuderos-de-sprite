"""
Inyección de fallas para demostrar el manejo de errores.

Un punto de falla activo hace que la operación correspondiente lance
`ServicioNoDisponible`, como si el módulo estuviera caído. Se activa:
  - por HTTP con el encabezado `X-Simular-Falla: gestion.registrar` (solo si
    PERMITIR_INYECCION_FALLAS=True), o
  - en pruebas con `with fallas.simular("gestion.registrar"): ...`.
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


@contextmanager
def simular(*puntos: str):
    desconocidos = set(puntos) - PUNTOS_DISPONIBLES.keys()
    if desconocidos:
        raise ValueError(f"Puntos de falla desconocidos: {sorted(desconocidos)}")
    token = _activas.set(_activas.get() | frozenset(puntos))
    try:
        yield
    finally:
        _activas.reset(token)


def verificar(punto: str) -> None:
    """Lanza ServicioNoDisponible si la falla `punto` está activa."""
    if punto in _activas.get():
        raise ServicioNoDisponible(f"Falla simulada: {PUNTOS_DISPONIBLES[punto]}.")
