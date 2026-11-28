import uuid

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from logistica_comun.errores import DatosInvalidos
from logistica_comun.permisos import EsClienteUOperador

from .models import Notificacion


class NotificacionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notificacion
        fields = [
            "id",
            "tipo",
            "guia",
            "destinatario_rol",
            "canal",
            "destino",
            "asunto",
            "mensaje",
            "estado",
            "creada_en",
        ]


class NotificacionesView(APIView):
    """Historial de avisos. El cliente ve los de sus envíos; el operador ve todos (soporte)."""

    permission_classes = [EsClienteUOperador]

    @extend_schema(
        tags=["notificaciones"],
        summary="Historial de notificaciones enviadas",
        parameters=[
            OpenApiParameter("guia", str, description="Filtra por número de guía"),
            OpenApiParameter("envio_id", str, description="Filtra por ID de envío (útil si no se generó guía)"),
        ],
        responses=NotificacionSerializer(many=True),
    )
    def get(self, request):
        consulta = Notificacion.objects.all()
        if request.user.es_cliente:
            consulta = consulta.filter(cliente_id=request.user.id)
        if guia := request.query_params.get("guia"):
            consulta = consulta.filter(guia=guia.strip().upper())
        if envio_id := request.query_params.get("envio_id"):
            try:
                consulta = consulta.filter(envio_id=uuid.UUID(envio_id))
            except ValueError as exc:
                raise DatosInvalidos("envio_id debe ser un UUID.") from exc
        return Response(NotificacionSerializer(consulta[:200], many=True).data)
