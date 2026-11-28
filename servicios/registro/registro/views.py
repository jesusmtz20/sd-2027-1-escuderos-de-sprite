from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from logistica_comun.errores import DatosInvalidos
from logistica_comun.esquema import PARAMETRO_SIMULAR_FALLA
from logistica_comun.permisos import EsCliente

from . import services
from .models import Envio
from .serializers import CrearEnvioSerializer, EnvioResumenSerializer, EnvioSerializer

ENCABEZADO_IDEMPOTENCIA = "Idempotency-Key"

PARAMETRO_IDEMPOTENCIA = OpenApiParameter(
    name=ENCABEZADO_IDEMPOTENCIA,
    type=str,
    location=OpenApiParameter.HEADER,
    required=True,
    description="Identificador único de la solicitud (p. ej. un UUID). Reenviarlo NO crea otro envío ni cobra dos veces.",
)


def codigo_http(envio: Envio) -> int:
    if envio.estado == Envio.Estado.CONFIRMADO:
        return 201
    if envio.motivo_cancelacion == Envio.MotivoCancelacion.PAGO_RECHAZADO:
        return 402
    if envio.motivo_cancelacion == Envio.MotivoCancelacion.FALLA_SERVICIO:
        return 503
    return 200


class EnviosView(APIView):
    permission_classes = [EsCliente]

    @extend_schema(
        tags=["envíos"],
        summary="Registrar y pagar un envío",
        description=(
            "Orquesta la saga: preautoriza el pago, genera la guía, registra el envío en Gestión de detalles "
            "y captura el cobro. 201 = CONFIRMADO; 402 = pago rechazado (sin guía); 503 = falla de un servicio "
            "(se anuló la preautorización, sin cargo)."
        ),
        request=CrearEnvioSerializer,
        parameters=[PARAMETRO_IDEMPOTENCIA, PARAMETRO_SIMULAR_FALLA],
        responses={
            201: EnvioSerializer,
            402: OpenApiResponse(EnvioSerializer, description="Pago rechazado: envío CANCELADO sin guía"),
            409: OpenApiResponse(description="Una solicitud con la misma clave sigue en proceso"),
            422: OpenApiResponse(description="La Idempotency-Key ya se usó con otros datos"),
            503: OpenApiResponse(EnvioSerializer, description="Falla de un servicio: envío CANCELADO sin cargo"),
        },
    )
    def post(self, request):
        clave = (request.headers.get(ENCABEZADO_IDEMPOTENCIA) or "").strip()
        if not clave:
            raise DatosInvalidos(f"Falta el encabezado {ENCABEZADO_IDEMPOTENCIA} (usa un UUID nuevo por cada envío).")
        if len(clave) > 100:
            raise DatosInvalidos(f"{ENCABEZADO_IDEMPOTENCIA} no puede tener más de 100 caracteres.")

        entrada = CrearEnvioSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        resultado = services.crear_envio(actor=request.user, datos=entrada.validated_data, clave_idempotencia=clave)

        respuesta = Response(EnvioSerializer(resultado.envio).data, status=codigo_http(resultado.envio))
        if resultado.reutilizado:
            respuesta["Idempotent-Replayed"] = "true"
        return respuesta

    @extend_schema(
        tags=["envíos"],
        summary="Mis envíos",
        parameters=[OpenApiParameter("estado", str, enum=[e for e, _ in Envio.Estado.choices])],
        responses=EnvioResumenSerializer(many=True),
    )
    def get(self, request):
        envios = services.listar_envios(actor=request.user, estado=request.query_params.get("estado"))
        return Response(EnvioResumenSerializer(envios[:200], many=True).data)


class EnvioDetalleView(APIView):
    permission_classes = [EsCliente]

    @extend_schema(tags=["envíos"], summary="Detalle de mi envío (por guía o por ID)", responses=EnvioSerializer)
    def get(self, request, identificador):
        envio = services.obtener_envio(actor=request.user, identificador=identificador)
        return Response(EnvioSerializer(envio).data)


class CancelarEnvioView(APIView):
    permission_classes = [EsCliente]

    @extend_schema(
        tags=["envíos"],
        summary="Cancelar mi envío",
        description=(
            "Solo mientras el paquete no esté en manos de la empresa: antes de que el repartidor lo recolecte "
            "o antes de que se reciba en sucursal. Reembolsa el cobro completo."
        ),
        request=None,
        parameters=[PARAMETRO_SIMULAR_FALLA],
        responses={200: EnvioSerializer, 409: OpenApiResponse(description="Ya no se puede cancelar")},
    )
    def post(self, request, identificador):
        envio = services.cancelar_envio(actor=request.user, identificador=identificador)
        return Response(EnvioSerializer(envio).data)
