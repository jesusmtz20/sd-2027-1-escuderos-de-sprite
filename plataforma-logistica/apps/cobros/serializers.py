from decimal import Decimal

from rest_framework import serializers

from . import tarifas
from .models import Recargo, Tarifa, Transaccion


class CotizacionEntradaSerializer(serializers.Serializer):
    origen_estado = serializers.CharField(help_text="Código ISO (CMX, JAL, YUC…), alias (CDMX) o nombre del estado")
    destino_estado = serializers.CharField()
    peso_kg = serializers.DecimalField(max_digits=6, decimal_places=2, min_value=Decimal("0.01"))
    largo_cm = serializers.DecimalField(max_digits=6, decimal_places=1, min_value=Decimal("1"))
    ancho_cm = serializers.DecimalField(max_digits=6, decimal_places=1, min_value=Decimal("1"))
    alto_cm = serializers.DecimalField(max_digits=6, decimal_places=1, min_value=Decimal("1"))
    servicio = serializers.ChoiceField(choices=tarifas.Servicio.TODOS, default=tarifas.Servicio.ESTANDAR)
    recoleccion_domicilio = serializers.BooleanField(default=False)
    valor_declarado = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0"), default=Decimal("0")
    )


class TarifaSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tarifa
        fields = ["servicio", "zona", "precio_base", "precio_kg_adicional", "dias_habiles"]


class RecargoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Recargo
        fields = ["codigo", "descripcion", "porcentaje", "monto_fijo", "minimo", "activo"]


class TransaccionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Transaccion
        fields = [
            "id",
            "referencia_envio",
            "cliente_id",
            "monto",
            "moneda",
            "estado",
            "tarjeta_ultimos4",
            "codigo_autorizacion",
            "codigo_rechazo",
            "motivo_rechazo",
            "creada_en",
            "capturada_en",
            "anulada_en",
            "reembolsada_en",
        ]
