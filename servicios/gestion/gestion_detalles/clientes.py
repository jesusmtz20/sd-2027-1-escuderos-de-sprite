"""
Llamadas de Gestión de detalles a otros servicios, por HTTP.

ÚNICO archivo del servicio que habla con otros servicios. El resto del código
llama a estas funciones como si fueran locales; aquí se decide la URL, el
timeout y cómo se traducen los errores (ver logistica_comun.http).
"""

from logistica_comun.settings_base import cliente

_monitoreo = cliente("Monitoreo", "URL_MONITOREO")
_notificaciones = cliente("Notificaciones", "URL_NOTIFICACIONES")
_registro = cliente("Registro", "URL_REGISTRO")


def publicar_evento_monitoreo(payload: dict) -> bool:
    return _monitoreo.post("/interno/eventos/", payload)["aplicado"]


def publicar_evento_notificaciones(payload: dict) -> int:
    return _notificaciones.post("/interno/eventos/", payload)["enviadas"]


def obtener_datos_logisticos(guia: str) -> dict | None:
    """Domicilio y contacto para el repartidor. Registro es el dueño de esos datos personales."""
    return _registro.get(f"/interno/envios/{guia}/datos-logisticos/", none_si_404=True)
