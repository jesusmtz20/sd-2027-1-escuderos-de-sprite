"""
API interna de Cobros: el ciclo de vida del dinero con consistencia fuerte.
Cada operación es idempotente para que Registro pueda reintentarla sin riesgo.
"""

import uuid

import pytest

from cobros.models import Transaccion

pytestmark = pytest.mark.django_db

APROBADA = "4242424242424242"
RECHAZADA = "4000000000009995"
SIN_RESPUESTA = "4000000000000119"


def preautorizar(interno, *, tarjeta=APROBADA, clave=None, referencia=None, monto="415.57", **encabezados):
    return interno.post(
        "/interno/transacciones/preautorizar/",
        {
            "clave_idempotencia": clave or f"preauth-{uuid.uuid4()}",
            "referencia_envio": str(referencia or uuid.uuid4()),
            "cliente_id": "cli-102",
            "monto": monto,
            "tarjeta": {"numero_tarjeta": tarjeta, "titular": "ANA", "expiracion": "12/30", "cvv": "123"},
        },
        format="json",
        **encabezados,
    )


def accion(interno, transaccion_id, nombre, **encabezados):
    return interno.post(f"/interno/transacciones/{transaccion_id}/{nombre}/", {}, format="json", **encabezados)


def test_cotizacion_interna(interno):
    respuesta = interno.post(
        "/interno/cotizaciones/",
        {
            "origen_estado": "CMX",
            "destino_estado": "YUC",
            "peso_kg": "3.2",
            "largo_cm": "30",
            "ancho_cm": "20",
            "alto_cm": "15",
            "servicio": "ESTANDAR",
            "recoleccion_domicilio": True,
            "valor_declarado": "0",
        },
        format="json",
    )

    assert respuesta.status_code == 200, respuesta.json()
    assert respuesta.json()["total"] == "415.57"


def test_preautorizacion_aprobada(interno):
    respuesta = preautorizar(interno)

    assert respuesta.status_code == 200
    assert respuesta.json()["estado"] == "PREAUTORIZADA"
    assert respuesta.json()["tarjeta_ultimos4"] == "4242"


def test_misma_clave_misma_operacion_devuelve_la_misma_transaccion(interno):
    referencia = uuid.uuid4()
    primera = preautorizar(interno, clave="preauth-2", referencia=referencia).json()
    segunda = preautorizar(interno, clave="preauth-2", referencia=referencia).json()

    assert primera["id"] == segunda["id"]
    assert Transaccion.objects.count() == 1


def test_misma_clave_para_otra_operacion_es_conflicto(interno):
    preautorizar(interno, clave="preauth-3")

    assert preautorizar(interno, clave="preauth-3").status_code == 409  # otra referencia de envío


def test_rechazo(interno):
    respuesta = preautorizar(interno, tarjeta=RECHAZADA)

    assert respuesta.status_code == 200  # el rechazo es una respuesta de negocio, no un error
    assert respuesta.json()["estado"] == "RECHAZADA"
    assert respuesta.json()["codigo_rechazo"] == "fondos_insuficientes"


def test_pasarela_sin_respuesta_responde_504_y_deja_constancia(interno):
    respuesta = preautorizar(interno, tarjeta=SIN_RESPUESTA)

    assert respuesta.status_code == 504
    assert respuesta.json()["error"] == "tiempo_agotado"
    assert Transaccion.objects.get().estado == Transaccion.Estado.ERROR


def test_capturar_dos_veces_cobra_una(interno):
    trans = preautorizar(interno).json()

    assert accion(interno, trans["id"], "capturar").json()["estado"] == "CAPTURADA"
    assert accion(interno, trans["id"], "capturar").json()["estado"] == "CAPTURADA"
    assert Transaccion.objects.get().capturada_en is not None


def test_anular_libera_la_retencion_y_no_aplica_a_lo_cobrado(interno):
    retenida = preautorizar(interno).json()
    cobrada = preautorizar(interno).json()
    accion(interno, cobrada["id"], "capturar")

    assert accion(interno, retenida["id"], "anular").json()["estado"] == "ANULADA"
    assert accion(interno, retenida["id"], "anular").json()["estado"] == "ANULADA"  # idempotente
    assert accion(interno, cobrada["id"], "anular").status_code == 409  # lo cobrado se reembolsa


def test_reembolsar_deja_al_cliente_sin_cargo_en_cualquier_punto(interno):
    retenida = preautorizar(interno).json()
    cobrada = preautorizar(interno).json()
    accion(interno, cobrada["id"], "capturar")

    assert accion(interno, retenida["id"], "reembolsar").json()["estado"] == "ANULADA"
    assert accion(interno, cobrada["id"], "reembolsar").json()["estado"] == "REEMBOLSADA"
    assert accion(interno, cobrada["id"], "reembolsar").json()["estado"] == "REEMBOLSADA"


def test_anular_por_referencia(interno):
    referencia = uuid.uuid4()
    preautorizar(interno, referencia=referencia)

    respuesta = interno.post(
        "/interno/transacciones/anular-por-referencia/", {"referencia_envio": str(referencia)}, format="json"
    )

    assert [t["estado"] for t in respuesta.json()] == ["ANULADA"]


def test_falla_simulada_de_captura(interno):
    trans = preautorizar(interno).json()

    respuesta = accion(interno, trans["id"], "capturar", HTTP_X_SIMULAR_FALLA="cobros.capturar")

    assert respuesta.status_code == 503
    assert Transaccion.objects.get().estado == Transaccion.Estado.PREAUTORIZADA


def test_transaccion_inexistente(interno):
    assert accion(interno, uuid.uuid4(), "capturar").status_code == 404


@pytest.mark.parametrize(
    "encabezados",
    [{}, {"HTTP_X_TOKEN_INTERNO": "falso"}, {"HTTP_X_USER_ROLE": "CLIENTE", "HTTP_X_USER_ID": "cli-102"}],
)
def test_la_api_interna_exige_token(anonimo, encabezados):
    respuesta = preautorizar(anonimo, **encabezados)

    assert respuesta.status_code == 401
    assert not Transaccion.objects.exists()
