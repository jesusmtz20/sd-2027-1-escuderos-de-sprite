import logging

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from logistica_comun.errores import ErrorDeDominio
from logistica_comun.permisos import EsOperadorSucursal, EsPersonalOperativo

from . import clientes, services
from . import maquina_estados as me
from .models import Empleado, Sucursal
from .serializers import AccionSerializer, EmpleadoSerializer, EnvioOperativoSerializer, EventoSerializer

logger = logging.getLogger("logistica.gestion")


def _datos_logisticos(empleado: Empleado, envio) -> dict | None:
    """
    Pide a Registro (dueño de los datos personales) solo lo que el empleado
    necesita para su tarea: el repartidor ve el domicilio de recolección o de
    entrega según la etapa; el operador ve ambos.
    """
    es_repartidor = empleado.rol == Empleado.Rol.REPARTIDOR
    if es_repartidor and envio.estado not in (me.Estado.RECOLECCION_ASIGNADA, me.Estado.EN_REPARTO):
        return None
    try:
        datos = clientes.obtener_datos_logisticos(envio.guia)
    except ErrorDeDominio as exc:
        logger.warning("Registro no disponible para %s: %s", envio.guia, exc)
        return {"disponible": False, "mensaje": "Los datos de contacto no están disponibles por ahora."}
    if datos is None:
        return None
    if es_repartidor:
        lado = "recoleccion" if envio.estado == me.Estado.RECOLECCION_ASIGNADA else "entrega"
        return {"disponible": True, lado: datos[lado]}
    return {"disponible": True, **datos}


class EnviosOperativosView(APIView):
    permission_classes = [EsPersonalOperativo]

    @extend_schema(
        tags=["operaciones"],
        summary="Envíos de mi sucursal (operador) o asignados a mí (repartidor)",
        parameters=[OpenApiParameter("estado", str, enum=list(me.Estado.TODOS))],
        responses=EnvioOperativoSerializer(many=True),
    )
    def get(self, request):
        _, consulta = services.listar_envios(actor=request.user, estado=request.query_params.get("estado"))
        return Response(EnvioOperativoSerializer(consulta[:200], many=True).data)


class EnvioOperativoDetalleView(APIView):
    permission_classes = [EsPersonalOperativo]

    @extend_schema(tags=["operaciones"], summary="Detalle operativo con bitácora completa")
    def get(self, request, guia):
        empleado, envio = services.obtener_envio(actor=request.user, guia=guia)
        cuerpo = EnvioOperativoSerializer(envio).data
        cuerpo["eventos"] = EventoSerializer(envio.eventos.select_related("sucursal", "repartidor"), many=True).data
        cuerpo["datos_logisticos"] = _datos_logisticos(empleado, envio)
        return Response(cuerpo)


class EventosEnvioView(APIView):
    """Registra un avance del paquete. Las reglas de quién puede hacer qué viven en la máquina de estados."""

    permission_classes = [EsPersonalOperativo]

    @extend_schema(
        tags=["operaciones"],
        summary="Registrar un cambio de estado del paquete",
        request=AccionSerializer,
        responses=EnvioOperativoSerializer,
    )
    def post(self, request, guia):
        entrada = AccionSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        datos = entrada.validated_data
        envio = services.aplicar_accion(
            actor=request.user,
            guia=guia,
            nuevo_estado=datos["estado"],
            repartidor_id=datos["repartidor_id"],
            recibido_por=datos["recibido_por"],
            tipo_incidencia=datos["tipo_incidencia"],
            descripcion=datos["descripcion"],
        )
        return Response(EnvioOperativoSerializer(envio).data, status=201)


class RepartidoresView(APIView):
    permission_classes = [EsOperadorSucursal]

    @extend_schema(tags=["operaciones"], summary="Repartidores de mi sucursal", responses=EmpleadoSerializer(many=True))
    def get(self, request):
        repartidores = services.repartidores_de(actor=request.user).select_related("sucursal")
        return Response(EmpleadoSerializer(repartidores, many=True).data)


class SucursalesView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(tags=["operaciones"], summary="Sucursales activas (dónde dejar un paquete)")
    def get(self, request):
        sucursales = Sucursal.objects.filter(activa=True)
        if estado := request.query_params.get("estado"):
            sucursales = sucursales.filter(estado=estado.upper())
        return Response(
            [{"codigo": s.codigo, "nombre": s.nombre, "ciudad": s.ciudad, "estado": s.estado} for s in sucursales]
        )
