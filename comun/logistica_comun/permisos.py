"""Permisos por rol (RBAC). Las reglas finas por objeto viven en el services.py de cada módulo."""

from rest_framework.permissions import BasePermission

from .autenticacion import Rol


class _TieneRol(BasePermission):
    roles: tuple = ()
    message = "No tienes permiso para realizar esta acción."

    def has_permission(self, request, view):
        return getattr(request.user, "rol", None) in self.roles


class EsCliente(_TieneRol):
    roles = (Rol.CLIENTE,)
    message = "Esta acción solo está disponible para clientes."


class EsOperadorSucursal(_TieneRol):
    roles = (Rol.OPERADOR_SUCURSAL,)
    message = "Esta acción solo está disponible para operadores de sucursal."


class EsRepartidor(_TieneRol):
    roles = (Rol.REPARTIDOR,)
    message = "Esta acción solo está disponible para repartidores."


class EsPersonalOperativo(_TieneRol):
    roles = Rol.PERSONAL_OPERATIVO
    message = "Esta acción solo está disponible para personal operativo (operadores y repartidores)."


class EsClienteUOperador(_TieneRol):
    roles = (Rol.CLIENTE, Rol.OPERADOR_SUCURSAL)


class EsServicioInterno(_TieneRol):
    roles = (Rol.SERVICIO,)
    message = "Ruta exclusiva para comunicación entre servicios."
