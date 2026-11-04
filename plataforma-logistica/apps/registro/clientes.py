"""
Puertos hacia otros módulos. ÚNICO archivo de Registro que puede importar a
otro módulo, y solo a través de su `interfaz`.

En la fase distribuida, cada función hará una petición HTTP con timeout al
servicio correspondiente (vía Service Discovery) y traducirá los errores de
red a `ServicioNoDisponible`. La saga en services.py no cambia.
"""

from apps.cobros import interfaz as cobros
from apps.gestion_detalles import interfaz as gestion
from apps.notificaciones import interfaz as notificaciones


# --- Cobros -----------------------------------------------------------------
def cotizar(**datos) -> dict:
    return cobros.cotizar(**datos)


def preautorizar(**datos) -> dict:
    return cobros.preautorizar(**datos)


def capturar(transaccion_id) -> dict:
    return cobros.capturar(transaccion_id)


def anular(transaccion_id) -> dict:
    return cobros.anular(transaccion_id)


def anular_por_referencia(referencia_envio) -> list[dict]:
    return cobros.anular_por_referencia(referencia_envio)


def reembolsar(transaccion_id) -> dict:
    return cobros.reembolsar(transaccion_id)


# --- Gestión de detalles ---------------------------------------------------
def registrar_en_gestion(**datos) -> dict:
    return gestion.registrar_envio(**datos)


def cancelar_en_gestion_por_cliente(*, guia: str, cliente_id: str) -> dict:
    return gestion.cancelar_por_cliente(guia=guia, cliente_id=cliente_id)


def cancelar_en_gestion_por_sistema(*, guia: str, motivo: str) -> dict | None:
    return gestion.cancelar_por_sistema(guia=guia, motivo=motivo)


def estado_en_gestion(guia: str) -> dict | None:
    return gestion.obtener_estado(guia)


# --- Notificaciones ----------------------------------------------------------
def notificar(**datos) -> int:
    return notificaciones.notificar_resultado_envio(**datos)
