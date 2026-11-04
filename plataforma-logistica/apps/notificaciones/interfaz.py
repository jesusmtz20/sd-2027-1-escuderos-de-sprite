"""CONTRATO PÚBLICO del módulo Notificaciones (lo usan Registro y el outbox de Gestión)."""

from apps.common import fallas

from . import services


def notificar_resultado_envio(
    *, tipo: str, envio_id, guia: str | None, cliente_id: str, remitente: dict, destinatario: dict, datos: dict
) -> int:
    fallas.verificar("notificaciones")
    return services.notificar_resultado_envio(
        tipo=tipo,
        envio_id=envio_id,
        guia=guia,
        cliente_id=cliente_id,
        remitente=remitente,
        destinatario=destinatario,
        datos=datos,
    )


def procesar_evento_operativo(payload: dict) -> int:
    fallas.verificar("notificaciones")
    return services.procesar_evento_operativo(payload)
