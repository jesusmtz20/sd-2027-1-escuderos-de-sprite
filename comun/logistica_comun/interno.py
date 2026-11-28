"""Base para las vistas de /interno/: solo las pueden llamar otros servicios."""

from rest_framework.views import APIView

from .autenticacion import AutenticacionInterna
from .errores import DatosInvalidos
from .permisos import EsServicioInterno


class VistaInterna(APIView):
    authentication_classes = [AutenticacionInterna]
    permission_classes = [EsServicioInterno]

    @staticmethod
    def validar(serializer_clase, datos) -> dict:
        serializer = serializer_clase(data=datos)
        if not serializer.is_valid():
            raise DatosInvalidos("Datos inválidos en la llamada interna.", detalles=serializer.errors)
        return serializer.validated_data
