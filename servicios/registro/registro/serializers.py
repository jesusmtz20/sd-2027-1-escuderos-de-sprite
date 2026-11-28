import re
from decimal import Decimal

from rest_framework import serializers

from logistica_comun import geografia

from .models import Envio

_TELEFONO = re.compile(r"^\d{10}$")
_CODIGO_POSTAL = re.compile(r"^\d{5}$")
_TARJETA = re.compile(r"^\d{13,19}$")
_EXPIRACION = re.compile(r"^(0[1-9]|1[0-2])/\d{2}$")
_CVV = re.compile(r"^\d{3,4}$")


class ContactoSerializer(serializers.Serializer):
    nombre = serializers.CharField(max_length=120)
    email = serializers.EmailField(required=False, allow_blank=True, default="")
    telefono = serializers.CharField(max_length=20, help_text="10 dígitos")

    def validate_telefono(self, valor):
        limpio = re.sub(r"[\s\-()+]", "", valor)
        if limpio.startswith("52") and len(limpio) == 12:
            limpio = limpio[2:]
        if not _TELEFONO.match(limpio):
            raise serializers.ValidationError("Debe tener 10 dígitos.")
        return limpio


class RemitenteSerializer(ContactoSerializer):
    email = serializers.EmailField(help_text="Aquí recibe la guía y los avisos")


class DireccionSerializer(serializers.Serializer):
    calle = serializers.CharField(max_length=120)
    numero = serializers.CharField(max_length=20)
    numero_interior = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    colonia = serializers.CharField(max_length=120)
    ciudad = serializers.CharField(max_length=80)
    estado = serializers.CharField(help_text="Código ISO (CMX, JAL, YUC…), alias (CDMX) o nombre")
    codigo_postal = serializers.CharField(max_length=5)
    referencias = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")

    def validate_estado(self, valor):
        try:
            return geografia.normalizar_estado(valor)
        except ValueError as exc:
            raise serializers.ValidationError(str(exc)) from exc

    def validate_codigo_postal(self, valor):
        if not _CODIGO_POSTAL.match(valor):
            raise serializers.ValidationError("Debe tener 5 dígitos.")
        return valor


class PaqueteSerializer(serializers.Serializer):
    peso_kg = serializers.DecimalField(max_digits=6, decimal_places=2, min_value=Decimal("0.01"))
    largo_cm = serializers.DecimalField(max_digits=6, decimal_places=1, min_value=Decimal("1"))
    ancho_cm = serializers.DecimalField(max_digits=6, decimal_places=1, min_value=Decimal("1"))
    alto_cm = serializers.DecimalField(max_digits=6, decimal_places=1, min_value=Decimal("1"))
    descripcion_contenido = serializers.CharField(max_length=200)
    valor_declarado = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0"),
        default=Decimal("0"),
        help_text="Si es mayor a 0 se contrata seguro",
    )


class PagoSerializer(serializers.Serializer):
    """Nunca se guarda: se manda a Cobros y solo se conservan los últimos 4 dígitos."""

    numero_tarjeta = serializers.CharField(help_text="Prueba: 4242424242424242 aprueba, 4000000000000002 rechaza")
    titular = serializers.CharField(max_length=120)
    expiracion = serializers.CharField(help_text="MM/AA")
    cvv = serializers.CharField()

    def validate_numero_tarjeta(self, valor):
        limpio = re.sub(r"[\s\-]", "", valor)
        if not _TARJETA.match(limpio):
            raise serializers.ValidationError("Debe tener entre 13 y 19 dígitos.")
        return limpio

    def validate_expiracion(self, valor):
        if not _EXPIRACION.match(valor):
            raise serializers.ValidationError("Usa el formato MM/AA.")
        return valor

    def validate_cvv(self, valor):
        if not _CVV.match(valor):
            raise serializers.ValidationError("Debe tener 3 o 4 dígitos.")
        return valor


class CrearEnvioSerializer(serializers.Serializer):
    remitente = RemitenteSerializer()
    origen = DireccionSerializer()
    destinatario = ContactoSerializer()
    destino = DireccionSerializer()
    paquete = PaqueteSerializer()
    servicio = serializers.ChoiceField(choices=Envio.Servicio.choices, default=Envio.Servicio.ESTANDAR)
    modalidad = serializers.ChoiceField(choices=Envio.Modalidad.choices)
    pago = PagoSerializer(write_only=True)


class EnvioSerializer(serializers.ModelSerializer):
    paquete = serializers.SerializerMethodField()
    costo = serializers.SerializerMethodField()
    rastreo = serializers.SerializerMethodField()

    class Meta:
        model = Envio
        fields = [
            "id",
            "guia",
            "estado",
            "motivo_cancelacion",
            "detalle_cancelacion",
            "servicio",
            "modalidad",
            "remitente",
            "origen",
            "destinatario",
            "destino",
            "paquete",
            "costo",
            "reembolso_estado",
            "rastreo",
            "creado_en",
            "confirmado_en",
            "cancelado_en",
        ]

    def get_paquete(self, envio) -> dict:
        return {
            "peso_kg": str(envio.peso_kg),
            "largo_cm": str(envio.largo_cm),
            "ancho_cm": str(envio.ancho_cm),
            "alto_cm": str(envio.alto_cm),
            "descripcion_contenido": envio.descripcion_contenido,
            "valor_declarado": str(envio.valor_declarado),
        }

    def get_costo(self, envio) -> dict:
        return {
            "total": str(envio.costo_total),
            "moneda": envio.cotizacion.get("moneda", "MXN"),
            "zona": envio.cotizacion.get("zona"),
            "peso_facturable_kg": envio.cotizacion.get("peso_facturable_kg"),
            "dias_habiles_estimados": envio.cotizacion.get("dias_habiles_estimados"),
            "desglose": envio.cotizacion.get("desglose"),
        }

    def get_rastreo(self, envio) -> str | None:
        if envio.guia and envio.estado == Envio.Estado.CONFIRMADO:
            return f"/api/v1/monitoreo/{envio.guia}/"
        return None


class EnvioResumenSerializer(serializers.ModelSerializer):
    destino = serializers.SerializerMethodField()

    class Meta:
        model = Envio
        fields = [
            "id",
            "guia",
            "estado",
            "motivo_cancelacion",
            "servicio",
            "modalidad",
            "destino",
            "costo_total",
            "creado_en",
        ]

    def get_destino(self, envio) -> str:
        return f"{envio.destino.get('ciudad', '')}, {envio.destino_estado}"
