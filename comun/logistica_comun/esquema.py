"""Documenta en Swagger los encabezados de identidad simulada."""

from drf_spectacular.extensions import OpenApiAuthenticationExtension
from drf_spectacular.utils import OpenApiParameter

from .autenticacion import ENCABEZADO_ID, ENCABEZADO_ROL, Rol


class EsquemaEncabezadosIdentidad(OpenApiAuthenticationExtension):
    target_class = "logistica_comun.autenticacion.AutenticacionPorEncabezados"
    name = ["RolUsuario", "IdUsuario"]

    def get_security_definition(self, auto_schema):
        return [
            {
                "type": "apiKey",
                "in": "header",
                "name": ENCABEZADO_ROL,
                "description": f"Rol del actor: {', '.join(Rol.TODOS)}",
            },
            {
                "type": "apiKey",
                "in": "header",
                "name": ENCABEZADO_ID,
                "description": "Identificador del actor, p. ej. cli-102, op-cmx-01, rep-yuc-01",
            },
        ]


PARAMETRO_SIMULAR_FALLA = OpenApiParameter(
    name="X-Simular-Falla",
    type=str,
    location=OpenApiParameter.HEADER,
    required=False,
    description=(
        "Solo para demos/pruebas. Puntos separados por coma: cobros.preautorizar, cobros.capturar, "
        "cobros.anular, cobros.reembolsar, gestion.registrar, gestion.cancelar, notificaciones."
    ),
)


def solo_api_publica(endpoints, **kwargs):
    """Hook de drf-spectacular: la documentación muestra solo /api/ (nunca /interno/ ni /salud/)."""
    return [endpoint for endpoint in endpoints if endpoint[0].startswith("/api/")]
