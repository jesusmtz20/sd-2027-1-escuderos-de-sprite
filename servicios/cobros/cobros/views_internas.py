"""
API INTERNA de Cobros: el contrato que usa Registro para orquestar la saga.

Todas las operaciones son idempotentes, así Registro puede reintentarlas sin
miedo a cobrar dos veces:
  - preautorizar: por `clave_idempotencia`
  - capturar / anular / reembolsar: por el estado de la transacción
"""

from rest_framework import serializers
from rest_framework.response import Response

from logistica_comun import fallas
from logistica_comun.interno import VistaInterna

from . import services
from .models import Transaccion
from .serializers import CotizacionEntradaSerializer


def a_dict(trans: Transaccion) -> dict:
    return {
        "id": str(trans.id),
        "estado": trans.estado,
        "monto": str(trans.monto),
        "moneda": trans.moneda,
        "codigo_rechazo": trans.codigo_rechazo,
        "motivo_rechazo": trans.motivo_rechazo,
        "tarjeta_ultimos4": trans.tarjeta_ultimos4,
    }


class TarjetaSerializer(serializers.Serializer):
    numero_tarjeta = serializers.CharField(max_length=19)
    titular = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    expiracion = serializers.CharField(max_length=5)
    cvv = serializers.CharField(max_length=4)


class PreautorizarSerializer(serializers.Serializer):
    clave_idempotencia = serializers.CharField(max_length=120)
    referencia_envio = serializers.UUIDField()
    cliente_id = serializers.CharField(max_length=64)
    monto = serializers.DecimalField(max_digits=12, decimal_places=2)
    tarjeta = TarjetaSerializer()


class ReferenciaSerializer(serializers.Serializer):
    referencia_envio = serializers.UUIDField()


class CotizarInterno(VistaInterna):
    def post(self, request):
        datos = self.validar(CotizacionEntradaSerializer, request.data)
        return Response(services.cotizar(**datos))


class Preautorizar(VistaInterna):
    def post(self, request):
        fallas.verificar("cobros.preautorizar")
        datos = self.validar(PreautorizarSerializer, request.data)
        return Response(a_dict(services.preautorizar(**{**datos, "tarjeta": dict(datos["tarjeta"])})))


class Capturar(VistaInterna):
    def post(self, request, transaccion_id):
        fallas.verificar("cobros.capturar")
        return Response(a_dict(services.capturar(transaccion_id)))


class Anular(VistaInterna):
    def post(self, request, transaccion_id):
        fallas.verificar("cobros.anular")
        return Response(a_dict(services.anular(transaccion_id)))


class AnularPorReferencia(VistaInterna):
    def post(self, request):
        fallas.verificar("cobros.anular")
        datos = self.validar(ReferenciaSerializer, request.data)
        return Response([a_dict(t) for t in services.anular_por_referencia(datos["referencia_envio"])])


class Reembolsar(VistaInterna):
    def post(self, request, transaccion_id):
        fallas.verificar("cobros.reembolsar")
        return Response(a_dict(services.reembolsar(transaccion_id)))
