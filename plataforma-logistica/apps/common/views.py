from django.db import connections
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response


@extend_schema(summary="Estado de salud: verifica la conexión a la base de cada módulo", tags=["salud"])
@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def salud(request):
    bases = {}
    for alias in connections:
        try:
            with connections[alias].cursor() as cursor:
                cursor.execute("SELECT 1")
            bases[alias] = "ok"
        except Exception:  # noqa: BLE001 - se reporta cualquier falla de conexión
            bases[alias] = "no disponible"
    sano = all(valor == "ok" for valor in bases.values())
    return Response({"estado": "ok" if sano else "degradado", "bases": bases}, status=200 if sano else 503)
