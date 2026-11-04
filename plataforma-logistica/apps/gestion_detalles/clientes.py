"""
Puertos hacia otros módulos. ÚNICO archivo de Gestión de detalles que puede
importar a otro módulo, y solo a través de su `interfaz`.

En la fase distribuida, estas funciones harán peticiones HTTP (con timeout)
o publicarán en una cola, sin que cambie el resto del módulo.
"""

from apps.monitoreo import interfaz as monitoreo
from apps.notificaciones import interfaz as notificaciones
from apps.registro import interfaz as registro


def publicar_evento_monitoreo(payload: dict) -> bool:
    return monitoreo.aplicar_evento(payload)


def publicar_evento_notificaciones(payload: dict) -> int:
    return notificaciones.procesar_evento_operativo(payload)


def obtener_datos_logisticos(guia: str) -> dict | None:
    return registro.obtener_datos_logisticos(guia)
