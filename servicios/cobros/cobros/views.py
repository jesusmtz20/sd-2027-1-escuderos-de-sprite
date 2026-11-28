from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from logistica_comun.errores import NoEncontrado
from logistica_comun.permisos import EsClienteUOperador

from . import services
from .models import Recargo, Tarifa, Transaccion
from .serializers import CotizacionEntradaSerializer, RecargoSerializer, TarifaSerializer, TransaccionSerializer


class CotizacionView(APIView):
    """Cotiza un envío antes de registrarlo. Público: no requiere encabezados."""

    permission_classes = [AllowAny]

    @extend_schema(
        tags=["cobros"],
        summary="Cotizar un envío",
        request=CotizacionEntradaSerializer,
        responses={200: inline_serializer("Cotizacion", fields={"total": serializers.CharField()})},
    )
    def post(self, request):
        entrada = CotizacionEntradaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        return Response(services.cotizar(**entrada.validated_data))


class TarifasView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(tags=["cobros"], summary="Tarifas y recargos vigentes")
    def get(self, request):
        return Response(
            {
                "tarifas": TarifaSerializer(Tarifa.objects.all(), many=True).data,
                "recargos": RecargoSerializer(Recargo.objects.filter(activo=True), many=True).data,
            }
        )


def _transacciones_visibles(actor):
    consulta = Transaccion.objects.all()
    if actor.es_cliente:
        consulta = consulta.filter(cliente_id=actor.id)
    return consulta


class TransaccionesView(APIView):
    """El cliente ve solo sus transacciones; el operador de sucursal ve todas (soporte)."""

    permission_classes = [EsClienteUOperador]

    @extend_schema(
        tags=["cobros"],
        summary="Listar transacciones",
        parameters=[OpenApiParameter("referencia_envio", str, description="ID del envío (UUID)")],
        responses=TransaccionSerializer(many=True),
    )
    def get(self, request):
        consulta = _transacciones_visibles(request.user)
        if referencia := request.query_params.get("referencia_envio"):
            consulta = consulta.filter(referencia_envio=referencia)
        return Response(TransaccionSerializer(consulta[:200], many=True).data)


class TransaccionDetalleView(APIView):
    permission_classes = [EsClienteUOperador]

    @extend_schema(tags=["cobros"], summary="Detalle de una transacción", responses=TransaccionSerializer)
    def get(self, request, transaccion_id):
        trans = _transacciones_visibles(request.user).filter(id=transaccion_id).first()
        if trans is None:
            raise NoEncontrado("Transacción no encontrada.")
        return Response(TransaccionSerializer(trans).data)
