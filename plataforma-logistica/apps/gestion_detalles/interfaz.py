"""CONTRATO PÚBLICO del módulo Gestión de detalles (usado por Registro)."""

from apps.common import fallas

from . import services
from .models import EnvioOperativo


def _a_dict(envio: EnvioOperativo | None) -> dict | None:
    if envio is None:
        return None
    return {"guia": envio.guia, "envio_id": str(envio.envio_id), "estado": envio.estado, "modalidad": envio.modalidad}


def registrar_envio(**datos) -> dict:
    fallas.verificar("gestion.registrar")
    return _a_dict(services.registrar_envio(**datos))


def cancelar_por_cliente(*, guia: str, cliente_id: str) -> dict:
    fallas.verificar("gestion.cancelar")
    return _a_dict(services.cancelar_por_cliente(guia=guia, cliente_id=cliente_id))


def cancelar_por_sistema(*, guia: str, motivo: str) -> dict | None:
    fallas.verificar("gestion.cancelar")
    return _a_dict(services.cancelar_por_sistema(guia=guia, motivo=motivo))


def obtener_estado(guia: str) -> dict | None:
    return _a_dict(EnvioOperativo.objects.filter(guia=guia).first())
