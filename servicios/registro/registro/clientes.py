"""
Llamadas de Registro a otros servicios, por HTTP.

ÚNICO archivo del servicio que habla con otros servicios. La saga de
services.py llama a estas funciones como si fueran locales; aquí se decide la
URL, el timeout y cómo se traducen los errores de red:
  - red caída, timeout o 5xx → ServicioNoDisponible (la saga reintenta)
  - 4xx → el mismo error de dominio del otro servicio (no se reintenta)

Descubrimiento de servicios: "http://cobros:8000" lo resuelve el DNS de Docker
a cualquiera de las réplicas vivas de Cobros.
"""

from logistica_comun.settings_base import cliente

_cobros = cliente("Cobros", "URL_COBROS")
_gestion = cliente("Gestión de detalles", "URL_GESTION")
_notificaciones = cliente("Notificaciones", "URL_NOTIFICACIONES")


# --- Cobros -----------------------------------------------------------------
def cotizar(**datos) -> dict:
    return _cobros.post("/interno/cotizaciones/", datos)


def preautorizar(**datos) -> dict:
    return _cobros.post("/interno/transacciones/preautorizar/", datos)


def capturar(transaccion_id) -> dict:
    return _cobros.post(f"/interno/transacciones/{transaccion_id}/capturar/")


def anular(transaccion_id) -> dict:
    return _cobros.post(f"/interno/transacciones/{transaccion_id}/anular/")


def anular_por_referencia(referencia_envio) -> list[dict]:
    return _cobros.post("/interno/transacciones/anular-por-referencia/", {"referencia_envio": referencia_envio})


def reembolsar(transaccion_id) -> dict:
    return _cobros.post(f"/interno/transacciones/{transaccion_id}/reembolsar/")


# --- Gestión de detalles ---------------------------------------------------
def registrar_en_gestion(**datos) -> dict:
    return _gestion.post("/interno/envios/", datos)


def cancelar_en_gestion_por_cliente(*, guia: str, cliente_id: str) -> dict:
    return _gestion.post(f"/interno/envios/{guia}/cancelar-por-cliente/", {"cliente_id": cliente_id})


def cancelar_en_gestion_por_sistema(*, guia: str, motivo: str) -> dict | None:
    return _gestion.post(f"/interno/envios/{guia}/cancelar-por-sistema/", {"motivo": motivo})["envio"]


def estado_en_gestion(guia: str) -> dict | None:
    return _gestion.get(f"/interno/envios/{guia}/estado/", none_si_404=True)


# --- Notificaciones ----------------------------------------------------------
def notificar(**datos) -> int:
    return _notificaciones.post("/interno/resultados/", datos)["enviadas"]
