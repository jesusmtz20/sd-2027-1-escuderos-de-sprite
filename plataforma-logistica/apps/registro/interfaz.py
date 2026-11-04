"""
CONTRATO PÚBLICO del módulo Registro.

Gestión de detalles lo usa para mostrar al personal operativo el domicilio y
el contacto que necesita para recolectar o entregar. Registro sigue siendo el
único dueño de los datos personales: nadie más los guarda completos.
"""

from .models import Envio


def _direccion(direccion: dict) -> str:
    interior = f" int. {direccion['numero_interior']}" if direccion.get("numero_interior") else ""
    return (
        f"{direccion['calle']} {direccion['numero']}{interior}, col. {direccion['colonia']}, "
        f"{direccion['ciudad']}, {direccion['estado']}, C.P. {direccion['codigo_postal']}"
    )


def obtener_datos_logisticos(guia: str) -> dict | None:
    envio = Envio.objects.filter(guia=guia, estado=Envio.Estado.CONFIRMADO).first()
    if envio is None:
        return None
    return {
        "recoleccion": {
            "contacto": envio.remitente["nombre"],
            "telefono": envio.remitente.get("telefono", ""),
            "direccion": _direccion(envio.origen),
            "referencias": envio.origen.get("referencias", ""),
        },
        "entrega": {
            "contacto": envio.destinatario["nombre"],
            "telefono": envio.destinatario.get("telefono", ""),
            "direccion": _direccion(envio.destino),
            "referencias": envio.destino.get("referencias", ""),
        },
        "contenido": envio.descripcion_contenido,
    }
