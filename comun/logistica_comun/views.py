from django.conf import settings
from django.db import connection
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .middleware import INSTANCIA


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def salud(request):
    """Lo usan el healthcheck de Docker y el gateway (/salud/<servicio>/). Revisa la base propia."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        base = "ok"
    except Exception:  # noqa: BLE001 - cualquier falla de conexión cuenta como caída
        base = "no disponible"
    cuerpo = {"servicio": settings.SERVICIO, "instancia": INSTANCIA, "base": base}
    return Response(cuerpo, status=200 if base == "ok" else 503)
