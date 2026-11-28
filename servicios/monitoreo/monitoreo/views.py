from drf_spectacular.utils import extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from logistica_comun.geografia import nombre_estado

from . import presentacion, services


class RastreoPublicoView(APIView):
    """
    Rastreo público por número de guía. No requiere identificarse y NO expone
    datos internos (repartidor, empleados, datos personales).
    """

    permission_classes = [AllowAny]

    @extend_schema(tags=["monitoreo"], summary="Rastrear un paquete por número de guía")
    def get(self, request, guia):
        rastreo = services.consultar(guia)
        return Response(
            {
                "guia": rastreo.guia,
                "estado": rastreo.estado_actual,
                "estado_texto": presentacion.ETIQUETAS.get(rastreo.estado_actual, rastreo.estado_actual),
                "servicio": rastreo.servicio,
                "modalidad": rastreo.modalidad,
                "origen": f"{rastreo.origen_ciudad}, {nombre_estado(rastreo.origen_estado)}",
                "destino": f"{rastreo.destino_ciudad}, {nombre_estado(rastreo.destino_estado)}",
                "ultima_actualizacion": rastreo.ultimo_evento_en,
                "entregado_en": rastreo.entregado_en,
                "historial": [
                    {
                        "estado": e.estado,
                        "descripcion": e.descripcion_publica,
                        "ubicacion": e.ubicacion,
                        "fecha": e.ocurrido_en,
                    }
                    for e in rastreo.eventos.all()
                ],
            }
        )
