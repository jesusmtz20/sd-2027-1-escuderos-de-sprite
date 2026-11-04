"""
Errores de dominio compartidos por todos los módulos.

Este archivo NO depende de Django, así que lo pueden usar la lógica pura y las
pruebas unitarias. `excepciones.py` los traduce a respuestas HTTP.
"""


class ErrorDeDominio(Exception):
    codigo = "error_de_dominio"
    estado_http = 400

    def __init__(self, mensaje: str, *, detalles=None):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.detalles = detalles


class DatosInvalidos(ErrorDeDominio):
    codigo = "datos_invalidos"
    estado_http = 400


class Prohibido(ErrorDeDominio):
    codigo = "prohibido"
    estado_http = 403


class NoEncontrado(ErrorDeDominio):
    codigo = "no_encontrado"
    estado_http = 404


class Conflicto(ErrorDeDominio):
    codigo = "conflicto"
    estado_http = 409


class TransicionNoPermitida(Conflicto):
    codigo = "transicion_no_permitida"


class SolicitudEnProceso(Conflicto):
    codigo = "solicitud_en_proceso"


class ClaveIdempotenciaReutilizada(ErrorDeDominio):
    """La misma Idempotency-Key llegó con un cuerpo distinto."""

    codigo = "clave_idempotencia_reutilizada"
    estado_http = 422


class ServicioNoDisponible(ErrorDeDominio):
    """Falla transitoria de otro módulo/servicio: se puede reintentar."""

    codigo = "servicio_no_disponible"
    estado_http = 503


class TiempoAgotado(ServicioNoDisponible):
    codigo = "tiempo_agotado"
    estado_http = 504
