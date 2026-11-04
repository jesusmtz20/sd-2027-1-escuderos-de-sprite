"""
CONTRATO PÚBLICO del módulo Cobros.

Es lo único que otros módulos pueden usar (a través de su `clientes.py`).
Recibe y devuelve tipos simples (dict, str, Decimal), nunca modelos de Django,
para que en la fase distribuida se reemplace por llamadas HTTP sin cambiar a
quien lo consume.
"""

from decimal import Decimal

from apps.common import fallas

from . import services
from .models import Transaccion


def _a_dict(trans: Transaccion) -> dict:
    return {
        "id": str(trans.id),
        "estado": trans.estado,
        "monto": str(trans.monto),
        "moneda": trans.moneda,
        "codigo_rechazo": trans.codigo_rechazo,
        "motivo_rechazo": trans.motivo_rechazo,
        "tarjeta_ultimos4": trans.tarjeta_ultimos4,
    }


def cotizar(**datos) -> dict:
    return services.cotizar(**datos)


def preautorizar(*, clave_idempotencia: str, referencia_envio, cliente_id: str, monto: Decimal, tarjeta: dict) -> dict:
    fallas.verificar("cobros.preautorizar")
    return _a_dict(
        services.preautorizar(
            clave_idempotencia=clave_idempotencia,
            referencia_envio=referencia_envio,
            cliente_id=cliente_id,
            monto=monto,
            tarjeta=tarjeta,
        )
    )


def capturar(transaccion_id) -> dict:
    fallas.verificar("cobros.capturar")
    return _a_dict(services.capturar(transaccion_id))


def anular(transaccion_id) -> dict:
    fallas.verificar("cobros.anular")
    return _a_dict(services.anular(transaccion_id))


def anular_por_referencia(referencia_envio) -> list[dict]:
    fallas.verificar("cobros.anular")
    return [_a_dict(t) for t in services.anular_por_referencia(referencia_envio)]


def reembolsar(transaccion_id) -> dict:
    fallas.verificar("cobros.reembolsar")
    return _a_dict(services.reembolsar(transaccion_id))
