"""
Identidad de quien hace la petición.

1. Usuarios (CLIENTE, OPERADOR_SUCURSAL, REPARTIDOR): llegan por el gateway con
   X-User-Role y X-User-Id. En producción el gateway validaría la sesión
   (JWT/OAuth) e inyectaría estos encabezados, descartando los del cliente; en
   este prototipo se confía en ellos para poder probar desde Postman/Swagger.

2. Servicios internos: las rutas /interno/ exigen X-Token-Interno, un secreto
   compartido que solo conocen los servicios. El gateway no enruta /interno/,
   así que desde fuera ni siquiera se alcanzan (defensa en profundidad).
"""

import hmac
import re
from dataclasses import dataclass

from django.conf import settings
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed

ENCABEZADO_ROL = "X-User-Role"
ENCABEZADO_ID = "X-User-Id"
ENCABEZADO_TOKEN = "X-Token-Interno"


class Rol:
    CLIENTE = "CLIENTE"
    OPERADOR_SUCURSAL = "OPERADOR_SUCURSAL"
    REPARTIDOR = "REPARTIDOR"
    SERVICIO = "SERVICIO"  # otro microservicio, nunca un usuario

    TODOS = (CLIENTE, OPERADOR_SUCURSAL, REPARTIDOR)
    PERSONAL_OPERATIVO = (OPERADOR_SUCURSAL, REPARTIDOR)


_PATRON_ID = re.compile(r"^[A-Za-z0-9_.\-]{1,64}$")


@dataclass(frozen=True)
class Actor:
    """Quién hace la petición. Sustituye a `request.user` sin tabla de usuarios."""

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


class AutenticacionInterna(BaseAuthentication):
    """Solo para las vistas de /interno/: valida el token compartido entre servicios."""

    def authenticate(self, request):
        token = request.headers.get(ENCABEZADO_TOKEN) or ""
        if not token:
            return None
        if not hmac.compare_digest(token.encode(), settings.TOKEN_INTERNO.encode()):
            raise AuthenticationFailed("Token interno inválido.")
        return Actor(id="servicio-interno", rol=Rol.SERVICIO), None

    def authenticate_header(self, request):
        return ENCABEZADO_TOKEN
