"""
API INTERNA de Registro: Gestión de detalles pide aquí el domicilio y el
contacto que el repartidor necesita. Registro sigue siendo el ÚNICO dueño de
los datos personales: nadie más los guarda completos.
"""

from rest_framework.response import Response

from logistica_comun.errores import NoEncontrado
from logistica_comun.interno import VistaInterna

from .models import Envio


def _direccion(direccion: dict) -> str:
    interior = f" int. {direccion['numero_interior']}" if direccion.get("numero_interior") else ""
    return (
        f"{direccion['calle']} {direccion['numero']}{interior}, col. {direccion['colonia']}, "
        f"{direccion['ciudad']}, {direccion['estado']}, C.P. {direccion['codigo_postal']}"
    )


class DatosLogisticos(VistaInterna):
    def get(self, request, guia):
        envio = Envio.objects.filter(guia=guia, estado=Envio.Estado.CONFIRMADO).first()
        if envio is None:
            raise NoEncontrado("No hay un envío confirmado con esa guía.")
        return Response(
            {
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
        )
