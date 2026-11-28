"""
Historia «Generación y pago de envío» (PRD §5) de punta a punta, a través del
gateway: Registro → Cobros → Gestión de detalles → Notificaciones, por HTTP.
"""

import re

from apoyo import (
    TARJETA_FONDOS_INSUFICIENTES,
    TARJETA_TIEMPO_AGOTADO,
    cliente_nuevo,
    crear_envio,
    datos_envio,
    operador,
    transacciones_de,
)


# --- Criterio 1: envío exitoso -----------------------------------------------------------
def test_envio_exitoso_genera_guia_confirma_y_notifica():
    cliente = cliente_nuevo()
    respuesta = crear_envio(cliente, datos_envio())

    assert respuesta.status_code == 201, respuesta.text
    envio = respuesta.json()
    assert envio["estado"] == "CONFIRMADO"
    assert re.match(r"^MX-CMX-YUC-\d{4}-[0-9A-Z]{8}$", envio["guia"])
    assert envio["costo"]["total"] == "415.57"

    # Cobros (otro servicio, otra base): el cargo quedó capturado una sola vez
    [transaccion] = transacciones_de(cliente, envio["id"])
    assert transaccion["estado"] == "CAPTURADA"

    # Gestión de detalles (otro servicio): el envío existe y lo ve el operador de origen
    detalle = operador("cmx").get(f"/api/v1/operaciones/envios/{envio['guia']}/")
    assert detalle.status_code == 200 and detalle.json()["estado"] == "CONFIRMADO"

    # Notificaciones (otro servicio): el remitente recibió su guía
    avisos = cliente.get("/api/v1/notificaciones/", params={"guia": envio["guia"]}).json()
    remitente = [a for a in avisos if a["tipo"] == "ENVIO_CONFIRMADO" and a["destinatario_rol"] == "REMITENTE"]
    assert remitente and envio["guia"] in remitente[0]["mensaje"]


# --- Criterio 2: pago rechazado -----------------------------------------------------------
def test_pago_rechazado_no_genera_guia_cancela_y_notifica_motivo():
    cliente = cliente_nuevo()
    respuesta = crear_envio(cliente, datos_envio(tarjeta=TARJETA_FONDOS_INSUFICIENTES))

    assert respuesta.status_code == 402, respuesta.text
    envio = respuesta.json()
    assert envio["guia"] is None
    assert envio["estado"] == "CANCELADO" and envio["motivo_cancelacion"] == "PAGO_RECHAZADO"
    assert transacciones_de(cliente, envio["id"])[0]["estado"] == "RECHAZADA"

    avisos = cliente.get("/api/v1/notificaciones/", params={"envio_id": envio["id"]}).json()
    assert [a["tipo"] for a in avisos] == ["PAGO_RECHAZADO"]
    assert "fondos suficientes" in avisos[0]["mensaje"]


# --- Criterio 3: falla a la mitad del proceso ----------------------------------------------
def test_si_gestion_falla_tras_reintentos_se_anula_la_preautorizacion():
    cliente = cliente_nuevo()
    respuesta = crear_envio(cliente, datos_envio(), fallas="gestion.registrar")

    assert respuesta.status_code == 503, respuesta.text
    envio = respuesta.json()
    assert envio["estado"] == "CANCELADO" and envio["motivo_cancelacion"] == "FALLA_SERVICIO"

    [transaccion] = transacciones_de(cliente, envio["id"])
    assert transaccion["estado"] == "ANULADA"  # se liberó la retención
    assert transaccion["capturada_en"] is None  # nunca se cobró

    # Gestión nunca guardó el envío
    assert operador("cmx").get(f"/api/v1/operaciones/envios/{envio['guia']}/").status_code == 404


def test_si_falla_la_captura_se_compensa_en_ambos_servicios():
    cliente = cliente_nuevo()
    respuesta = crear_envio(cliente, datos_envio(), fallas="cobros.capturar")

    assert respuesta.status_code == 503
    envio = respuesta.json()
    assert transacciones_de(cliente, envio["id"])[0]["estado"] == "ANULADA"
    # Gestión sí alcanzó a guardarlo: la compensación lo canceló allá también
    detalle = operador("cmx").get(f"/api/v1/operaciones/envios/{envio['guia']}/").json()
    assert detalle["estado"] == "CANCELADO"


def test_pasarela_sin_respuesta_cancela_sin_cargo():
    cliente = cliente_nuevo()
    respuesta = crear_envio(cliente, datos_envio(tarjeta=TARJETA_TIEMPO_AGOTADO))

    assert respuesta.status_code == 503
    envio = respuesta.json()
    assert envio["guia"] is None
    assert transacciones_de(cliente, envio["id"])[0]["estado"] == "ERROR"


# --- Idempotencia --------------------------------------------------------------------------
def test_reintentar_la_misma_solicitud_no_cobra_ni_registra_dos_veces():
    cliente = cliente_nuevo()
    datos = datos_envio()
    primera = crear_envio(cliente, datos, clave="pedido-123")
    segunda = crear_envio(cliente, datos, clave="pedido-123")

    assert primera.status_code == segunda.status_code == 201
    assert segunda.headers["Idempotent-Replayed"] == "true"
    assert primera.json()["guia"] == segunda.json()["guia"]
    assert len(cliente.get("/api/v1/envios/").json()) == 1
    assert len(transacciones_de(cliente, primera.json()["id"])) == 1


def test_misma_clave_con_otros_datos_se_rechaza():
    cliente = cliente_nuevo()
    crear_envio(cliente, datos_envio(), clave="pedido-xyz")
    otros = datos_envio()
    otros["paquete"]["peso_kg"] = "9.0"

    assert crear_envio(cliente, otros, clave="pedido-xyz").status_code == 422
