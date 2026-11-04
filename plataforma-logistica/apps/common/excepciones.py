"""Traduce los errores de dominio a respuestas HTTP con un formato uniforme."""

import logging

from django.db import DatabaseError
from rest_framework.response import Response
from rest_framework.views import exception_handler

from .errores import ErrorDeDominio

logger = logging.getLogger("logistica.errores")


def manejador_excepciones(exc, context):
    if isinstance(exc, ErrorDeDominio):
        cuerpo = {"error": exc.codigo, "mensaje": exc.mensaje}
        if exc.detalles is not None:
            cuerpo["detalles"] = exc.detalles
        return Response(cuerpo, status=exc.estado_http)

    if isinstance(exc, DatabaseError):
        # Una base caída (p. ej. la de un módulo o una región) no debe tirar todo:
        # se responde 503 para que el cliente reintente.
        logger.exception("Error de base de datos")
        return Response(
            {"error": "servicio_no_disponible", "mensaje": "Un componente no está disponible. Intenta de nuevo."},
            status=503,
        )

    respuesta = exception_handler(exc, context)
    if respuesta is not None and isinstance(respuesta.data, dict) and "detail" in respuesta.data:
        respuesta.data = {"error": getattr(exc, "default_code", "error"), "mensaje": respuesta.data["detail"]}
    elif respuesta is not None:
        respuesta.data = {
            "error": "datos_invalidos",
            "mensaje": "Revisa los datos enviados.",
            "detalles": respuesta.data,
        }
    return respuesta
