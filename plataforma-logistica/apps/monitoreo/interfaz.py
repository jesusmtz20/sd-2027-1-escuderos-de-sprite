"""CONTRATO PÚBLICO del módulo Monitoreo (lo consume el outbox de Gestión de detalles)."""

from apps.common import fallas

from . import services


def aplicar_evento(payload: dict) -> bool:
    fallas.verificar("monitoreo")
    return services.aplicar_evento(payload)
