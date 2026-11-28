import socket

from django.conf import settings
from django.http import JsonResponse

from . import contexto, fallas
from .http import ENCABEZADO_FALLAS, ENCABEZADO_REQUEST_ID

INSTANCIA = socket.gethostname()


class ContextoPeticionMiddleware:
    """
    Para cada petición:
      - toma el X-Request-Id que puso el gateway (o el servicio que llamó) para
        que aparezca en los logs y se reenvíe a los servicios siguientes;
      - activa las fallas simuladas de X-Simular-Falla (solo en demos);
      - agrega X-Servicio y X-Instancia a la respuesta, para ver qué réplica atendió.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        token = contexto.fijar_request_id(request.headers.get(ENCABEZADO_REQUEST_ID))
        try:
            respuesta = self._con_fallas(request)
        finally:
            contexto.restaurar(token)
        respuesta["X-Servicio"] = settings.SERVICIO
        respuesta["X-Instancia"] = INSTANCIA
        return respuesta

    def _con_fallas(self, request):
        valor = request.headers.get(ENCABEZADO_FALLAS)
        if not valor or not settings.PERMITIR_INYECCION_FALLAS:
            return self.get_response(request)

        puntos = [p.strip().lower() for p in valor.split(",") if p.strip()]
        if desconocidos := fallas.desconocidos(puntos):
            return JsonResponse(
                {
                    "error": "datos_invalidos",
                    "mensaje": f"Puntos de falla desconocidos en {ENCABEZADO_FALLAS}: {desconocidos}",
                    "detalles": {"puntos_disponibles": sorted(fallas.PUNTOS_DISPONIBLES)},
                },
                status=400,
            )
        with fallas.simular(*puntos):
            return self.get_response(request)
