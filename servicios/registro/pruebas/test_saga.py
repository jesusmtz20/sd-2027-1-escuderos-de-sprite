"""
Saga de creación del envío (PRD §5 y §7), con los otros servicios simulados.
Cubre los tres criterios de aceptación y qué pasa cuando cada servicio se cae.
"""

import re
import uuid

import pytest

from registro import services
from registro.models import AvisoPendiente, Envio

pytestmark = pytest.mark.django_db

TARJETA_APROBADA = "4242424242424242"
TARJETA_RECHAZADA = "4000000000009995"


def datos_envio(*, tarjeta=TARJETA_APROBADA, modalidad="RECOLECCION_DOMICILIO"):
    return {
        "remitente": {"nombre": "Ana Torres", "email": "ana@example.com", "telefono": "55 1234 5678"},
        "origen": {
            "calle": "Av. Insurgentes Sur",
            "numero": "1602",
            "colonia": "Crédito Constructor",
            "ciudad": "Ciudad de México",
            "estado": "CDMX",
            "codigo_postal": "03940",
        },
        "destinatario": {"nombre": "Carlos Pérez", "telefono": "9991234567"},
        "destino": {
            "calle": "Calle 60",
            "numero": "491",
            "colonia": "Centro",
            "ciudad": "Mérida",
            "estado": "YUC",
            "codigo_postal": "97000",
        },
        "paquete": {
            "peso_kg": "3.2",
            "largo_cm": "30",
            "ancho_cm": "20",
            "alto_cm": "15",
            "descripcion_contenido": "Libros",
            "valor_declarado": "0",
        },
        "servicio": "ESTANDAR",
        "modalidad": modalidad,
        "pago": {"numero_tarjeta": tarjeta, "titular": "ANA TORRES", "expiracion": "12/30", "cvv": "123"},
    }


def crear(api, datos=None, clave=None):
    return api.post(
        "/api/v1/envios/", datos or datos_envio(), format="json", HTTP_IDEMPOTENCY_KEY=clave or str(uuid.uuid4())
    )


# --- Criterio 1 ---------------------------------------------------------------------------
def test_envio_exitoso(cliente, sistema):
    respuesta = crear(cliente)

    assert respuesta.status_code == 201, respuesta.json()
    envio = respuesta.json()
    assert envio["estado"] == "CONFIRMADO"
    assert re.match(r"^MX-CMX-YUC-\d{4}-[0-9A-Z]{8}$", envio["guia"])
    assert sistema.transaccion_de(envio["id"])["estado"] == "CAPTURADA"
    assert sistema.gestion[envio["guia"]] == "CONFIRMADO"
    [aviso] = sistema.avisos
    assert aviso["tipo"] == "ENVIO_CONFIRMADO" and aviso["guia"] == envio["guia"]
    # El orden importa: se cobra DESPUÉS de que Gestión guardó el envío
    assert sistema.llamadas.index("registrar_en_gestion") < sistema.llamadas.index("capturar")


# --- Criterio 2 ---------------------------------------------------------------------------
def test_pago_rechazado(cliente, sistema):
    respuesta = crear(cliente, datos_envio(tarjeta=TARJETA_RECHAZADA))

    assert respuesta.status_code == 402
    envio = respuesta.json()
    assert envio["guia"] is None
    assert envio["motivo_cancelacion"] == "PAGO_RECHAZADO"
    assert not sistema.gestion  # nunca llegó a Gestión
    [aviso] = sistema.avisos
    assert aviso["tipo"] == "PAGO_RECHAZADO" and aviso["guia"] is None
    assert "fondos suficientes" in aviso["datos"]["motivo"]


# --- Criterio 3 ---------------------------------------------------------------------------
def test_gestion_caida_anula_la_preautorizacion(cliente, sistema):
    sistema.caidos.add("gestion")

    respuesta = crear(cliente)

    assert respuesta.status_code == 503
    envio = respuesta.json()
    assert envio["motivo_cancelacion"] == "FALLA_SERVICIO"
    assert sistema.transaccion_de(envio["id"])["estado"] == "ANULADA"
    assert sistema.llamadas.count("registrar_en_gestion") == 3  # se reintentó antes de compensar
    assert "capturar" not in sistema.llamadas  # nunca se cobró
    assert sistema.avisos[0]["tipo"] == "ENVIO_CANCELADO_FALLA"


def test_falla_intermitente_de_gestion_se_supera_con_un_reintento(cliente, sistema):
    sistema.fallas_restantes["registrar_en_gestion"] = 1

    assert crear(cliente).status_code == 201
    assert sistema.llamadas.count("registrar_en_gestion") == 2


def test_falla_en_la_captura_compensa_en_cobros_y_en_gestion(cliente, sistema):
    sistema.caidos.add("capturar")

    respuesta = crear(cliente)

    assert respuesta.status_code == 503
    envio = respuesta.json()
    assert sistema.transaccion_de(envio["id"])["estado"] == "ANULADA"
    assert sistema.gestion[envio["guia"]] == "CANCELADO"


def test_cobros_caido_no_crea_nada(cliente, sistema):
    sistema.caidos.add("cobros")

    respuesta = crear(cliente)

    assert respuesta.status_code == 503
    assert not Envio.objects.exists()  # ni siquiera se pudo cotizar


def test_compensacion_fallida_queda_para_conciliacion(cliente, sistema):
    sistema.caidos.update({"registrar_en_gestion", "reembolsar"})
    envio = Envio.objects.get(id=crear(cliente).json()["id"])
    assert envio.requiere_conciliacion
    assert sistema.transaccion_de(envio.id)["estado"] == "PREAUTORIZADA"  # la retención sigue activa

    sistema.caidos.clear()
    resultado = services.conciliar(minutos=0)

    envio.refresh_from_db()
    assert resultado["compensados"] == 1
    assert not envio.requiere_conciliacion
    assert sistema.transaccion_de(envio.id)["estado"] == "ANULADA"


def test_notificaciones_caido_no_revierte_el_envio_y_el_aviso_se_reenvia(cliente, sistema):
    sistema.caidos.add("notificaciones")

    respuesta = crear(cliente)

    assert respuesta.status_code == 201  # el envío se confirma de todos modos
    assert AvisoPendiente.objects.count() == 1

    sistema.caidos.clear()
    resultado = services.conciliar()

    assert resultado["avisos_reenviados"] == 1
    assert not AvisoPendiente.objects.exists()
    assert sistema.avisos[0]["guia"] == respuesta.json()["guia"]


def test_conciliacion_completa_un_envio_interrumpido(sistema):
    """Si el proceso murió entre Gestión y la captura, se recupera hacia adelante."""
    envio = Envio.objects.create(
        cliente_id="cli-1",
        clave_idempotencia="k",
        huella_solicitud="h",
        servicio="ESTANDAR",
        modalidad="RECOLECCION_DOMICILIO",
        remitente={"nombre": "Ana", "email": "a@b.mx", "telefono": "5512345678"},
        origen={"ciudad": "CDMX"},
        destinatario={"nombre": "Carlos", "telefono": "9991234567"},
        destino={"ciudad": "Mérida"},
        origen_estado="CMX",
        destino_estado="YUC",
        peso_kg="3.2",
        largo_cm="30",
        ancho_cm="20",
        alto_cm="15",
        descripcion_contenido="Libros",
        cotizacion={"total": "415.57"},
        costo_total="415.57",
        region="CENTRO",
        guia="MX-CMX-YUC-2026-ABCDEFGH",
    )
    trans = sistema.preautorizar(
        clave_idempotencia="x",
        referencia_envio=envio.id,
        cliente_id="cli-1",
        monto="415.57",
        tarjeta={"numero_tarjeta": "4242"},
    )
    envio.transaccion_id = trans["id"]
    envio.save()
    sistema.gestion[envio.guia] = "CONFIRMADO"

    assert services.conciliar(minutos=0)["completados"] == 1
    envio.refresh_from_db()
    assert envio.estado == "CONFIRMADO"
    assert trans["estado"] == "CAPTURADA"


# --- Idempotencia ------------------------------------------------------------------------
def test_reintentar_la_misma_solicitud_no_vuelve_a_cobrar(cliente, sistema):
    primera = crear(cliente, clave="pedido-1")
    segunda = crear(cliente, clave="pedido-1")

    assert primera.status_code == segunda.status_code == 201
    assert segunda["Idempotent-Replayed"] == "true"
    assert primera.json()["guia"] == segunda.json()["guia"]
    assert sistema.llamadas.count("preautorizar") == 1
    assert Envio.objects.count() == 1


def test_misma_clave_con_otros_datos(cliente, sistema):
    crear(cliente, clave="pedido-2")
    otros = datos_envio()
    otros["paquete"]["peso_kg"] = "9"

    assert crear(cliente, otros, clave="pedido-2").status_code == 422


def test_la_respuesta_repetida_conserva_el_codigo(cliente, sistema):
    datos = datos_envio(tarjeta=TARJETA_RECHAZADA)
    assert crear(cliente, datos, clave="r").status_code == 402
    assert crear(cliente, datos, clave="r").status_code == 402
    assert sistema.llamadas.count("preautorizar") == 1


# --- Cancelación ------------------------------------------------------------------------------
def test_cancelar_antes_de_la_recoleccion_reembolsa(cliente, sistema):
    envio = crear(cliente).json()

    respuesta = cliente.post(f"/api/v1/envios/{envio['guia']}/cancelar/")

    assert respuesta.status_code == 200
    assert respuesta.json()["reembolso_estado"] == "COMPLETADO"
    assert sistema.transaccion_de(envio["id"])["estado"] == "REEMBOLSADA"
    assert sistema.avisos[-1]["tipo"] == "ENVIO_CANCELADO_CLIENTE"


def test_no_se_cancela_si_ya_fue_recolectado(cliente, sistema):
    envio = crear(cliente).json()
    sistema.gestion[envio["guia"]] = "RECOLECTADO"

    respuesta = cliente.post(f"/api/v1/envios/{envio['guia']}/cancelar/")

    assert respuesta.status_code == 409
    assert respuesta.json()["error"] == "transicion_no_permitida"
    assert sistema.transaccion_de(envio["id"])["estado"] == "CAPTURADA"


def test_reembolso_fallido_queda_pendiente_y_se_concilia(cliente, sistema):
    envio = crear(cliente).json()
    sistema.caidos.add("reembolsar")

    respuesta = cliente.post(f"/api/v1/envios/{envio['guia']}/cancelar/")
    assert respuesta.json()["reembolso_estado"] == "PENDIENTE"

    sistema.caidos.clear()
    services.conciliar(minutos=0)

    assert Envio.objects.get(id=envio["id"]).reembolso_estado == "COMPLETADO"
    assert sistema.transaccion_de(envio["id"])["estado"] == "REEMBOLSADA"


# --- Identidad y validaciones --------------------------------------------------------------
def test_sin_identidad_401(anonimo, sistema):
    assert crear(anonimo).status_code == 401


def test_el_personal_no_crea_envios(como, sistema):
    assert crear(como("OPERADOR_SUCURSAL", "op-cmx-01")).status_code == 403


def test_sin_idempotency_key(cliente, sistema):
    assert cliente.post("/api/v1/envios/", datos_envio(), format="json").status_code == 400
    assert not sistema.llamadas


def test_datos_invalidos(cliente, sistema):
    datos = datos_envio()
    datos["destino"]["estado"] = "Texas"

    assert crear(cliente, datos).status_code == 400
    assert not sistema.llamadas


def test_un_cliente_no_ve_envios_de_otro(cliente, como, sistema):
    guia = crear(cliente).json()["guia"]
    intruso = como("CLIENTE", "cli-intruso")

    assert intruso.get(f"/api/v1/envios/{guia}/").status_code == 404
    assert intruso.post(f"/api/v1/envios/{guia}/cancelar/").status_code == 404
    assert cliente.get(f"/api/v1/envios/{guia}/").status_code == 200
