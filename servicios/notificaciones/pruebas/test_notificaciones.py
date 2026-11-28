"""Notificaciones: avisos por resultado del envío y por cada avance, sin duplicados."""

import uuid

import pytest

from notificaciones.models import ContactoEnvio, Notificacion

pytestmark = pytest.mark.django_db

GUIA = "MX-CMX-YUC-2026-ABCDEFGH"
REMITENTE = {"nombre": "Ana Torres", "email": "ana@example.com", "telefono": "5512345678"}
DESTINATARIO = {"nombre": "Carlos Pérez", "email": "", "telefono": "9991234567"}


def resultado(interno, tipo="ENVIO_CONFIRMADO", *, guia=GUIA, envio_id=None, cliente_id="cli-102", datos=None, **enc):
    return interno.post(
        "/interno/resultados/",
        {
            "tipo": tipo,
            "envio_id": str(envio_id or uuid.uuid4()),
            "guia": guia,
            "cliente_id": cliente_id,
            "remitente": REMITENTE,
            "destinatario": DESTINATARIO,
            "datos": datos or {"total": "415.57", "instruccion": "Un repartidor pasará por tu paquete."},
        },
        format="json",
        **enc,
    )


def evento(interno, estado, **extra):
    return interno.post(
        "/interno/eventos/",
        {
            "evento_id": str(uuid.uuid4()),
            "guia": GUIA,
            "estado": estado,
            "destino": {"estado": "YUC", "ciudad": "Mérida"},
            "ubicacion": {"ciudad": "Mérida", "estado": "Yucatán", "sucursal": "Sucursal Mérida"},
            **extra,
        },
        format="json",
    )


def test_confirmacion_avisa_por_correo_y_sms_y_guarda_contactos(interno):
    assert resultado(interno).json() == {"enviadas": 2}

    remitente = Notificacion.objects.get(destinatario_rol="REMITENTE")
    assert remitente.canal == "EMAIL" and GUIA in remitente.mensaje and "415.57" in remitente.mensaje
    assert Notificacion.objects.get(destinatario_rol="DESTINATARIO").canal == "SMS"
    assert ContactoEnvio.objects.filter(guia=GUIA).count() == 2


def test_pago_rechazado_sin_guia(interno):
    respuesta = resultado(
        interno, "PAGO_RECHAZADO", guia=None, datos={"motivo": "La tarjeta no tiene fondos suficientes."}
    )

    assert respuesta.json() == {"enviadas": 1}
    aviso = Notificacion.objects.get()
    assert aviso.guia == "" and "fondos suficientes" in aviso.mensaje
    assert not ContactoEnvio.objects.exists()


def test_un_resultado_repetido_no_se_envia_dos_veces(interno):
    envio_id = uuid.uuid4()
    resultado(interno, envio_id=envio_id)

    assert resultado(interno, envio_id=envio_id).json() == {"enviadas": 0}
    assert Notificacion.objects.count() == 2


def test_evento_operativo_avisa_a_quien_corresponde(interno):
    resultado(interno)

    assert evento(interno, "EN_REPARTO").json() == {"enviadas": 1}
    assert Notificacion.objects.get(tipo="EN_REPARTO").destinatario_rol == "DESTINATARIO"


def test_evento_sin_plantilla_no_avisa(interno):
    assert evento(interno, "CONFIRMADO").json() == {"enviadas": 0}


def test_evento_antes_que_los_contactos_pide_reintento(interno):
    """El outbox lo reintentará cuando el aviso de confirmación haya llegado."""
    assert evento(interno, "RECOLECCION_ASIGNADA").status_code == 503

    resultado(interno)
    assert evento(interno, "RECOLECCION_ASIGNADA").json() == {"enviadas": 1}


def test_el_cliente_ve_solo_sus_avisos(interno, cliente, como):
    envio_id = uuid.uuid4()
    resultado(interno, envio_id=envio_id)

    assert len(cliente.get("/api/v1/notificaciones/", {"guia": GUIA}).json()) == 2
    assert len(cliente.get("/api/v1/notificaciones/", {"envio_id": str(envio_id)}).json()) == 2
    assert como("CLIENTE", "cli-otro").get("/api/v1/notificaciones/").json() == []
    assert cliente.get("/api/v1/notificaciones/", {"envio_id": "no-es-uuid"}).status_code == 400


def test_falla_simulada(interno):
    assert resultado(interno, HTTP_X_SIMULAR_FALLA="notificaciones").status_code == 503


def test_la_api_interna_exige_token(anonimo):
    assert resultado(anonimo).status_code == 401
