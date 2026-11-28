"""
API INTERNA de Notificaciones:
  - /resultados/: Registro avisa el resultado del alta (confirmado, rechazado, cancelado).
  - /eventos/: el outbox de Gestión avisa cada avance del paquete.
Ambas son idempotentes: un aviso repetido no se envía dos veces.
"""

from rest_framework import serializers
from rest_framework.response import Response

from logistica_comun import fallas
from logistica_comun.errores import DatosInvalidos
from logistica_comun.interno import VistaInterna

from . import plantillas, services


class ResultadoSerializer(serializers.Serializer):
    tipo = serializers.ChoiceField(choices=list(plantillas.DIRECTAS))
    envio_id = serializers.UUIDField()
    guia = serializers.CharField(max_length=32, allow_null=True, required=False, default=None)
    cliente_id = serializers.CharField(max_length=64)
    remitente = serializers.DictField()
    destinatario = serializers.DictField()
    datos = serializers.DictField(required=False, default=dict)


class RecibirResultado(VistaInterna):
    def post(self, request):
        fallas.verificar("notificaciones")
        datos = self.validar(ResultadoSerializer, request.data)
        return Response({"enviadas": services.notificar_resultado_envio(**datos)})


class RecibirEvento(VistaInterna):
    def post(self, request):
        fallas.verificar("notificaciones")
        if faltan := [c for c in ("evento_id", "guia", "estado") if c not in request.data]:
            raise DatosInvalidos(f"Evento incompleto, faltan: {', '.join(faltan)}.")
        return Response({"enviadas": services.procesar_evento_operativo(request.data)})
