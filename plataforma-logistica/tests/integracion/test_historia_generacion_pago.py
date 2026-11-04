"""
Historia de usuario «Generación y pago de envío» (sección 5 del PRD):
sus tres criterios de aceptación, más idempotencia y fallas de Cobros.
"""

import re

import pytest
from django.utils import timezone

from apps.cobros.models import Transaccion
from apps.common.errores import ServicioNoDisponible
from apps.gestion_detalles import interfaz as interfaz_gestion
from apps.gestion_detalles.models import EnvioOperativo
from apps.notificaciones.models import Notificacion
from apps.registro import services as servicios_registro
from apps.registro.models import Envio

from .utilidades import TARJETA_FONDOS_INSUFICIENTES, TARJETA_TIEMPO_AGOTADO, crear_envio, datos_envio

pytestmark = pytest.mark.django_db(databases="__all__")


# --- Criterio 1: envío exitoso ---------------------------------------------------------
def test_envio_exitoso_genera_guia_confirma_y_notifica(cliente):
    respuesta = crear_envio(cliente, datos_envio())

    assert respuesta.status_code == 201, respuesta.json()
    cuerpo = respuesta.json()
    assert cuerpo["estado"] == "CONFIRMADO"
    assert re.match(rf"^MX-CMX-YUC-{timezone.localdate().year}-[0-9A-Z]{{8}}$", cuerpo["guia"])
    assert cuerpo["costo"]["total"] == "415.57"  # 3.5 kg facturables, zona 3, con recolección
    assert cuerpo["rastreo"] == f"/api/v1/monitoreo/{cuerpo['guia']}/"

    assert Transaccion.objects.get(referencia_envio=cuerpo["id"]).estado == Transaccion.Estado.CAPTURADA
    assert EnvioOperativo.objects.get(guia=cuerpo["guia"]).estado == "CONFIRMADO"

    aviso = Notificacion.objects.get(tipo="ENVIO_CONFIRMADO", destinatario_rol="REMITENTE")
    assert cuerpo["guia"] in aviso.mensaje
    assert aviso.canal == "EMAIL" and aviso.destino == "ana@example.com"
    # El destinatario no dio correo: se le avisa por SMS
    assert Notificacion.objects.get(tipo="ENVIO_CONFIRMADO", destinatario_rol="DESTINATARIO").canal == "SMS"

    historial = cliente.get("/api/v1/notificaciones/", {"guia": cuerpo["guia"]}).json()
    assert {n["tipo"] for n in historial} == {"ENVIO_CONFIRMADO"}


# --- Criterio 2: pago rechazado ----------------------------------------------------------
def test_pago_rechazado_no_genera_guia_cancela_y_notifica_motivo(cliente):
    respuesta = crear_envio(cliente, datos_envio(numero_tarjeta=TARJETA_FONDOS_INSUFICIENTES))

    assert respuesta.status_code == 402
    cuerpo = respuesta.json()
    assert cuerpo["guia"] is None
    assert cuerpo["estado"] == "CANCELADO"
    assert cuerpo["motivo_cancelacion"] == "PAGO_RECHAZADO"

    assert Transaccion.objects.get(referencia_envio=cuerpo["id"]).estado == Transaccion.Estado.RECHAZADA
    assert not EnvioOperativo.objects.exists()

    aviso = Notificacion.objects.get(tipo="PAGO_RECHAZADO")
    assert "fondos suficientes" in aviso.mensaje
    assert aviso.guia == ""
    # Sin guía, el cliente encuentra el aviso con el ID del envío
    historial = cliente.get("/api/v1/notificaciones/", {"envio_id": cuerpo["id"]}).json()
    assert len(historial) == 1


# --- Criterio 3: falla a la mitad del proceso --------------------------------------------
def test_si_gestion_falla_tras_reintentos_se_anula_la_preautorizacion(cliente):
    respuesta = crear_envio(cliente, datos_envio(), HTTP_X_SIMULAR_FALLA="gestion.registrar")

    assert respuesta.status_code == 503
    cuerpo = respuesta.json()
    assert cuerpo["estado"] == "CANCELADO"
    assert cuerpo["motivo_cancelacion"] == "FALLA_SERVICIO"

    transaccion = Transaccion.objects.get(referencia_envio=cuerpo["id"])
    assert transaccion.estado == Transaccion.Estado.ANULADA  # se liberó la retención
    assert transaccion.capturada_en is None  # nunca se cobró
    assert not EnvioOperativo.objects.exists()
    assert Notificacion.objects.filter(tipo="ENVIO_CANCELADO_FALLA").exists()


def test_gestion_se_reintenta_tres_veces_antes_de_compensar(cliente, monkeypatch):
    intentos = []

    def caido(**datos):
        intentos.append(datos["guia"])
        raise ServicioNoDisponible("Gestión caída")

    monkeypatch.setattr(interfaz_gestion, "registrar_envio", caido)
    respuesta = crear_envio(cliente, datos_envio())

    assert respuesta.status_code == 503
    assert len(intentos) == 3
    assert len(set(intentos)) == 1  # se reintenta con la misma guía (operación idempotente)


def test_falla_transitoria_de_gestion_se_supera_con_reintento(cliente, monkeypatch):
    original = interfaz_gestion.registrar_envio
    intentos = []

    def intermitente(**datos):
        intentos.append(1)
        if len(intentos) == 1:
            raise ServicioNoDisponible("hipo de red")
        return original(**datos)

    monkeypatch.setattr(interfaz_gestion, "registrar_envio", intermitente)
    respuesta = crear_envio(cliente, datos_envio())

    assert respuesta.status_code == 201
    assert len(intentos) == 2
    assert EnvioOperativo.objects.count() == 1


def test_si_falla_la_captura_se_compensa_todo(cliente):
    respuesta = crear_envio(cliente, datos_envio(), HTTP_X_SIMULAR_FALLA="cobros.capturar")

    assert respuesta.status_code == 503
    cuerpo = respuesta.json()
    assert Transaccion.objects.get(referencia_envio=cuerpo["id"]).estado == Transaccion.Estado.ANULADA
    # Gestión alcanzó a guardarlo: la compensación lo cancela allá también
    assert EnvioOperativo.objects.get(envio_id=cuerpo["id"]).estado == "CANCELADO"


def test_pasarela_sin_respuesta_cancela_sin_cargo(cliente):
    respuesta = crear_envio(cliente, datos_envio(numero_tarjeta=TARJETA_TIEMPO_AGOTADO))

    assert respuesta.status_code == 503
    cuerpo = respuesta.json()
    assert cuerpo["guia"] is None
    assert Transaccion.objects.get(referencia_envio=cuerpo["id"]).estado == Transaccion.Estado.ERROR


def test_compensacion_fallida_queda_para_conciliacion(cliente):
    respuesta = crear_envio(cliente, datos_envio(), HTTP_X_SIMULAR_FALLA="gestion.registrar,cobros.reembolsar")
    envio = Envio.objects.get(id=respuesta.json()["id"])
    transaccion = Transaccion.objects.get(referencia_envio=envio.id)

    assert envio.estado == "CANCELADO" and envio.requiere_conciliacion
    assert transaccion.estado == Transaccion.Estado.PREAUTORIZADA  # la retención sigue activa

    resultado = servicios_registro.conciliar(minutos=0)

    envio.refresh_from_db()
    transaccion.refresh_from_db()
    assert resultado["compensados"] == 1
    assert not envio.requiere_conciliacion
    assert transaccion.estado == Transaccion.Estado.ANULADA


# --- Idempotencia --------------------------------------------------------------------------
def test_reenviar_la_misma_solicitud_no_cobra_ni_registra_dos_veces(cliente):
    datos = datos_envio()
    primera = crear_envio(cliente, datos, clave="pedido-123")
    segunda = crear_envio(cliente, datos, clave="pedido-123")

    assert primera.status_code == segunda.status_code == 201
    assert segunda["Idempotent-Replayed"] == "true"
    assert primera.json()["guia"] == segunda.json()["guia"]
    assert Envio.objects.count() == 1
    assert Transaccion.objects.count() == 1
    assert EnvioOperativo.objects.count() == 1


def test_la_respuesta_repetida_conserva_el_codigo_original(cliente):
    datos = datos_envio(numero_tarjeta=TARJETA_FONDOS_INSUFICIENTES)
    assert crear_envio(cliente, datos, clave="rechazo-1").status_code == 402
    assert crear_envio(cliente, datos, clave="rechazo-1").status_code == 402
    assert Transaccion.objects.count() == 1


def test_misma_clave_con_otros_datos_se_rechaza(cliente):
    crear_envio(cliente, datos_envio(), clave="pedido-xyz")
    otros = datos_envio()
    otros["paquete"]["peso_kg"] = "9.0"

    respuesta = crear_envio(cliente, otros, clave="pedido-xyz")

    assert respuesta.status_code == 422
    assert Envio.objects.count() == 1


def test_la_clave_es_por_cliente(como):
    primero = crear_envio(como("CLIENTE", "cli-1"), datos_envio(), clave="misma")
    segundo = crear_envio(como("CLIENTE", "cli-2"), datos_envio(), clave="misma")

    assert primero.status_code == segundo.status_code == 201
    assert primero.json()["guia"] != segundo.json()["guia"]


def test_sin_idempotency_key_no_se_procesa(cliente):
    respuesta = cliente.post("/api/v1/envios/", datos_envio(), format="json")

    assert respuesta.status_code == 400
    assert not Envio.objects.exists()


def test_datos_invalidos_no_crean_nada(cliente):
    datos = datos_envio(destino_estado="Texas")
    datos["paquete"]["peso_kg"] = "80"

    respuesta = crear_envio(cliente, datos)

    assert respuesta.status_code == 400
    assert not Envio.objects.exists() and not Transaccion.objects.exists()
