"""API INTERNA de Monitoreo: recibe los eventos que publica el outbox de Gestión de detalles."""

from rest_framework.response import Response

from logistica_comun import fallas
from logistica_comun.errores import DatosInvalidos
from logistica_comun.interno import VistaInterna

from . import services

CAMPOS_EVENTO = ("evento_id", "guia", "estado", "modalidad", "servicio", "origen", "destino", "ocurrido_en")


class RecibirEvento(VistaInterna):
    """Idempotente: un evento repetido responde {"aplicado": false} y no cambia nada."""

    def post(self, request):
        fallas.verificar("monitoreo")
        if faltan := [c for c in CAMPOS_EVENTO if c not in request.data]:
            raise DatosInvalidos(f"Evento incompleto, faltan: {', '.join(faltan)}.")
        return Response({"aplicado": services.aplicar_evento(request.data)})
