from django.conf import settings
from django.http import JsonResponse

from . import fallas

ENCABEZADO = "X-Simular-Falla"


class InyeccionFallasMiddleware:
    """Activa las fallas simuladas pedidas en el encabezado X-Simular-Falla."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        valor = request.headers.get(ENCABEZADO)
        if not valor or not settings.PERMITIR_INYECCION_FALLAS:
            return self.get_response(request)

        puntos = [p.strip().lower() for p in valor.split(",") if p.strip()]
        desconocidos = sorted(set(puntos) - fallas.PUNTOS_DISPONIBLES.keys())
        if desconocidos:
            return JsonResponse(
                {
                    "error": "datos_invalidos",
                    "mensaje": f"Puntos de falla desconocidos en {ENCABEZADO}: {desconocidos}",
                    "detalles": {"puntos_disponibles": sorted(fallas.PUNTOS_DISPONIBLES)},
                },
                status=400,
            )
        with fallas.simular(*puntos):
            return self.get_response(request)
