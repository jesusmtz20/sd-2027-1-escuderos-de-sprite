"""
API INTERNA de Gestión de detalles: la usa Registro para dar de alta el envío
pagado y para cancelarlo (por el cliente o como compensación de la saga).
"""

from rest_framework import serializers
from rest_framework.response import Response

from logistica_comun import fallas
from logistica_comun.errores import NoEncontrado
from logistica_comun.interno import VistaInterna

from . import maquina_estados as me
from . import outbox, services
from .models import EnvioOperativo


def a_dict(envio: EnvioOperativo | None) -> dict | None:
    if envio is None:
        return None
    return {"guia": envio.guia, "envio_id": str(envio.envio_id), "estado": envio.estado, "modalidad": envio.modalidad}


class RegistrarSerializer(serializers.Serializer):
    envio_id = serializers.UUIDField()
    guia = serializers.CharField(max_length=32)
    modalidad = serializers.ChoiceField(choices=me.Modalidad.TODAS)
    servicio = serializers.CharField(max_length=20)
    origen_estado = serializers.CharField(max_length=3)
    origen_ciudad = serializers.CharField(max_length=80)
    destino_estado = serializers.CharField(max_length=3)
    destino_ciudad = serializers.CharField(max_length=80)
    peso_facturable_kg = serializers.DecimalField(max_digits=6, decimal_places=1)
    region = serializers.CharField(max_length=20)


class CancelarClienteSerializer(serializers.Serializer):
    cliente_id = serializers.CharField(max_length=64)


class CancelarSistemaSerializer(serializers.Serializer):
    motivo = serializers.CharField(max_length=255)


class RegistrarEnvio(VistaInterna):
    """Idempotente por envio_id: Registro puede reintentar sin duplicar."""

    def post(self, request):
        fallas.verificar("gestion.registrar")
        datos = self.validar(RegistrarSerializer, request.data)
        return Response(a_dict(services.registrar_envio(**datos)), status=201)


class CancelarPorCliente(VistaInterna):
    def post(self, request, guia):
        fallas.verificar("gestion.cancelar")
        datos = self.validar(CancelarClienteSerializer, request.data)
        return Response(a_dict(services.cancelar_por_cliente(guia=guia, cliente_id=datos["cliente_id"])))


class CancelarPorSistema(VistaInterna):
    """Compensación: si el envío no alcanzó a guardarse, responde {"envio": null}."""

    def post(self, request, guia):
        fallas.verificar("gestion.cancelar")
        datos = self.validar(CancelarSistemaSerializer, request.data)
        return Response({"envio": a_dict(services.cancelar_por_sistema(guia=guia, motivo=datos["motivo"]))})


class EstadoEnvio(VistaInterna):
    def get(self, request, guia):
        envio = EnvioOperativo.objects.filter(guia=guia).first()
        if envio is None:
            raise NoEncontrado(f"No existe el envío con guía {guia}.")
        return Response(a_dict(envio))


class EstadoOutbox(VistaInterna):
    """Para diagnóstico y para el script de demo: cuántos eventos faltan por entregar."""

    def get(self, request):
        return Response(outbox.resumen())
