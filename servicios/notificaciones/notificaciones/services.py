"""
Envío de notificaciones. En este prototipo el "envío" se registra en la base y
se imprime en la consola del servidor; no se manda correo ni SMS reales.
Cada aviso tiene una clave de idempotencia, así que un evento repetido nunca
genera dos avisos.
"""

import logging

from django.db import IntegrityError, transaction

from logistica_comun.errores import ServicioNoDisponible
from logistica_comun.geografia import ESTADOS

from . import plantillas
from .models import ContactoEnvio, Notificacion

logger = logging.getLogger("logistica.notificaciones")


def _entregar(*, clave: str, tipo: str, rol: str, contacto: dict, plantilla, datos: dict, envio_id, guia, cliente_id):
    medio = plantillas.canal_para(contacto)
    if medio is None:
        logger.warning("Sin medio de contacto para %s (%s, %s)", rol, tipo, guia or envio_id)
        return None
    canal, destino = medio
    asunto, mensaje = plantillas.renderizar(plantilla, datos)
    try:
        with transaction.atomic():
            notificacion = Notificacion.objects.create(
                clave_idempotencia=clave,
                tipo=tipo,
                envio_id=envio_id,
                guia=guia or "",
                cliente_id=cliente_id or "",
                destinatario_rol=rol,
                canal=canal,
                destino=destino,
                asunto=asunto,
                mensaje=mensaje,
            )
    except IntegrityError:
        return None  # ya se había enviado (evento repetido)
    # Aquí iría la integración real con un proveedor de correo/SMS.
    logger.info("[%s → %s] %s | %s", canal, destino, asunto, mensaje)
    return notificacion


def notificar_resultado_envio(
    *, tipo: str, envio_id, guia: str | None, cliente_id: str, remitente: dict, destinatario: dict, datos: dict
) -> int:
    if tipo not in plantillas.DIRECTAS:
        raise ValueError(f"Tipo de notificación desconocido: {tipo}")

    # Guardamos los medios de contacto para avisar de los avances posteriores.
    if guia:
        for rol, contacto in ((plantillas.REMITENTE, remitente), (plantillas.DESTINATARIO, destinatario)):
            ContactoEnvio.objects.update_or_create(
                envio_id=envio_id,
                rol=rol,
                defaults={
                    "guia": guia,
                    "cliente_id": cliente_id,
                    "nombre": contacto.get("nombre", ""),
                    "email": contacto.get("email") or "",
                    "telefono": contacto.get("telefono") or "",
                },
            )

    contexto = {
        "guia": guia or "",
        "remitente_nombre": remitente.get("nombre", ""),
        "destinatario_nombre": destinatario.get("nombre", ""),
        **datos,
    }
    contactos = {plantillas.REMITENTE: remitente, plantillas.DESTINATARIO: destinatario}
    enviadas = 0
    for rol, plantilla in plantillas.DIRECTAS[tipo].items():
        if _entregar(
            clave=f"{tipo}:{envio_id}:{rol}",
            tipo=tipo,
            rol=rol,
            contacto=contactos[rol],
            plantilla=plantilla,
            datos=contexto,
            envio_id=envio_id,
            guia=guia,
            cliente_id=cliente_id,
        ):
            enviadas += 1
    return enviadas


def procesar_evento_operativo(payload: dict) -> int:
    plantillas_evento = plantillas.OPERATIVAS.get(payload["estado"])
    if not plantillas_evento:
        return 0

    contactos = {c.rol: c for c in ContactoEnvio.objects.filter(guia=payload["guia"])}
    if not contactos:
        # El aviso de confirmación (que trae los contactos) puede llegar DESPUÉS que el
        # primer evento operativo: respondemos 503 para que el outbox lo reintente luego.
        raise ServicioNoDisponible(f"Aún no se registran los contactos de la guía {payload['guia']}.")

    ubicacion = payload.get("ubicacion") or {}
    destino = payload.get("destino") or {}
    contexto = {
        "guia": payload["guia"],
        "ubicacion": ubicacion.get("sucursal") or ubicacion.get("ciudad", ""),
        "destino": f"{destino.get('ciudad', '')}, {ESTADOS.get(destino.get('estado', ''), '')}".strip(", "),
        "recibido_por": payload.get("recibido_por", ""),
        "incidencia": plantillas.INCIDENCIAS.get(payload.get("tipo_incidencia", ""), "en revisión"),
    }
    enviadas = 0
    for rol, plantilla in plantillas_evento.items():
        contacto = contactos.get(rol)
        if contacto is None:
            continue
        if _entregar(
            clave=f"evento:{payload['evento_id']}:{rol}",
            tipo=payload["estado"],
            rol=rol,
            contacto={"email": contacto.email, "telefono": contacto.telefono},
            plantilla=plantilla,
            datos=contexto,
            envio_id=contacto.envio_id,
            guia=payload["guia"],
            cliente_id=contacto.cliente_id,
        ):
            enviadas += 1
    return enviadas
