"""
Errores de dominio compartidos por todos los servicios.

No depende de Django. `excepciones.py` los convierte en respuestas HTTP con el
cuerpo {"error": <codigo>, "mensaje": ...}, y `http.py` hace el camino inverso:
cuando otro servicio responde con ese cuerpo, se vuelve a lanzar la MISMA
excepción en quien hizo la llamada. Así un 409 de Gestión llega como
TransicionNoPermitida a Registro, igual que cuando eran módulos de un monolito.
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


class NoAutenticado(ErrorDeDominio):
    codigo = "no_autenticado"
    estado_http = 401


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
    """Falla transitoria de otro servicio (caído, base caída, red): se puede reintentar."""

    codigo = "servicio_no_disponible"
    estado_http = 503


class TiempoAgotado(ServicioNoDisponible):
    codigo = "tiempo_agotado"
    estado_http = 504


def _todas(clase):
    for hija in clase.__subclasses__():
        yield hija
        yield from _todas(hija)


def por_codigo(codigo: str, estado_http: int) -> type[ErrorDeDominio]:
    """Clase de error que corresponde a un código recibido por HTTP."""
    for clase in _todas(ErrorDeDominio):
        if clase.codigo == codigo:
            return clase
    # Códigos propios de DRF o desconocidos: se elige por el estado HTTP.
    if estado_http >= 500:
        return ServicioNoDisponible
    return {401: NoAutenticado, 403: Prohibido, 404: NoEncontrado, 409: Conflicto}.get(estado_http, ErrorDeDominio)
