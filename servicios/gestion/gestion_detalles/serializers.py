from rest_framework import serializers

from . import maquina_estados as me
from .models import Empleado, EnvioOperativo, EventoEnvio


class AccionSerializer(serializers.Serializer):
    estado = serializers.ChoiceField(choices=[e for e in me.Estado.TODOS if e != me.Estado.CANCELADO])
    repartidor_id = serializers.CharField(required=False, allow_blank=True, default="")
    recibido_por = serializers.CharField(required=False, allow_blank=True, default="", max_length=120)
    tipo_incidencia = serializers.ChoiceField(
        choices=list(me.TIPOS_INCIDENCIA), required=False, allow_blank=True, default=""
    )
    descripcion = serializers.CharField(required=False, allow_blank=True, default="", max_length=500)


class EventoSerializer(serializers.ModelSerializer):
    sucursal = serializers.CharField(source="sucursal.nombre", default=None)
    repartidor = serializers.CharField(source="repartidor.identificador", default=None)

    class Meta:
        model = EventoEnvio
        fields = [
            "id",
            "estado_anterior",
            "estado",
            "actor_rol",
            "actor_id",
            "sucursal",
            "repartidor",
            "tipo_incidencia",
            "recibido_por",
            "descripcion",
            "ocurrido_en",
        ]


class EnvioOperativoSerializer(serializers.ModelSerializer):
    sucursal_origen = serializers.CharField(source="sucursal_origen.codigo")
    sucursal_destino = serializers.CharField(source="sucursal_destino.codigo")
    repartidor = serializers.CharField(source="repartidor.identificador", default=None)
    siguientes_estados = serializers.SerializerMethodField()

    class Meta:
        model = EnvioOperativo
        fields = [
            "guia",
            "estado",
            "estado_antes_incidencia",
            "modalidad",
            "servicio",
            "origen_estado",
            "origen_ciudad",
            "destino_estado",
            "destino_ciudad",
            "peso_facturable_kg",
            "sucursal_origen",
            "sucursal_destino",
            "repartidor",
            "siguientes_estados",
            "actualizado_en",
        ]

    def get_siguientes_estados(self, envio) -> list[str]:
        return me.siguientes_estados(envio.estado, envio.modalidad, envio.mismo_hub, envio.estado_antes_incidencia)


class EmpleadoSerializer(serializers.ModelSerializer):
    sucursal = serializers.CharField(source="sucursal.codigo")

    class Meta:
        model = Empleado
        fields = ["identificador", "nombre", "rol", "sucursal"]
