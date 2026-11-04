"""
Identidad simulada por encabezados HTTP.

En producción, el API Gateway valida la sesión (JWT/OAuth) y reenvía a los
servicios internos los encabezados X-User-Role y X-User-Id, eliminando los que
haya mandado el cliente. Aquí el monolito confía en ellos para poder probar
los flujos desde Postman o Swagger sin construir un servicio de autenticación.
"""

import re
from dataclasses import dataclass

from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed

ENCABEZADO_ROL = "X-User-Role"
ENCABEZADO_ID = "X-User-Id"


class Rol:
    CLIENTE = "CLIENTE"
    OPERADOR_SUCURSAL = "OPERADOR_SUCURSAL"
    REPARTIDOR = "REPARTIDOR"

    TODOS = (CLIENTE, OPERADOR_SUCURSAL, REPARTIDOR)
    PERSONAL_OPERATIVO = (OPERADOR_SUCURSAL, REPARTIDOR)


_PATRON_ID = re.compile(r"^[A-Za-z0-9_.\-]{1,64}$")


@dataclass(frozen=True)
class Actor:
    """Quién hace la petición. Sustituye a `request.user` sin usar la tabla de usuarios de Django."""

    id: str
    rol: str

    @property
    def is_authenticated(self) -> bool:
        return True

    @property
    def is_anonymous(self) -> bool:
        return False

    @property
    def es_cliente(self) -> bool:
        return self.rol == Rol.CLIENTE

    @property
    def es_operador(self) -> bool:
        return self.rol == Rol.OPERADOR_SUCURSAL

    @property
    def es_repartidor(self) -> bool:
        return self.rol == Rol.REPARTIDOR

    def __str__(self) -> str:
        return f"{self.rol}:{self.id}"


class AutenticacionPorEncabezados(BaseAuthentication):
    def authenticate(self, request):
        rol = (request.headers.get(ENCABEZADO_ROL) or "").strip().upper()
        identificador = (request.headers.get(ENCABEZADO_ID) or "").strip()

        if not rol and not identificador:
            return None  # petición anónima; los permisos deciden si se permite

        if not rol or not identificador:
            raise AuthenticationFailed(f"Se requieren ambos encabezados: {ENCABEZADO_ROL} y {ENCABEZADO_ID}.")
        if rol not in Rol.TODOS:
            raise AuthenticationFailed(f"Rol desconocido '{rol}'. Valores válidos: {', '.join(Rol.TODOS)}.")
        if not _PATRON_ID.match(identificador):
            raise AuthenticationFailed(
                f"{ENCABEZADO_ID} inválido: usa letras, números, '-', '_' o '.', máximo 64 caracteres."
            )

        return Actor(id=identificador, rol=rol), None

    def authenticate_header(self, request):
        # Hace que DRF responda 401 (no 403) cuando faltan credenciales.
        return ENCABEZADO_ROL
