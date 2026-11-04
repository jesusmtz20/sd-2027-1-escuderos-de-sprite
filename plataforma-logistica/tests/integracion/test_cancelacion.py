"""El cliente cancela mientras el paquete no esté en manos de la empresa."""

import pytest

from apps.cobros.models import Transaccion
from apps.gestion_detalles.models import EnvioOperativo
from apps.notificaciones.models import Notificacion
from apps.registro.models import Envio

from .utilidades import avanzar, crear_envio_confirmado

pytestmark = pytest.mark.django_db(databases="__all__")


def _cancelar(api, guia):
    return api.post(f"/api/v1/envios/{guia}/cancelar/")


def test_cancelar_antes_de_la_recoleccion_reembolsa(cliente):
    guia = crear_envio_confirmado(cliente)

    respuesta = _cancelar(cliente, guia)

    assert respuesta.status_code == 200, respuesta.json()
    assert respuesta.json()["estado"] == "CANCELADO"
    assert respuesta.json()["reembolso_estado"] == "COMPLETADO"
    envio = Envio.objects.get(guia=guia)
    assert Transaccion.objects.get(id=envio.transaccion_id).estado == Transaccion.Estado.REEMBOLSADA
    assert EnvioOperativo.objects.get(guia=guia).estado == "CANCELADO"
    assert Notificacion.objects.filter(guia=guia, tipo="ENVIO_CANCELADO_CLIENTE").count() == 2


def test_se_puede_cancelar_con_recoleccion_asignada(cliente, como):
    guia = crear_envio_confirmado(cliente)
    avanzar(como("OPERADOR_SUCURSAL", "op-cmx-01"), guia, "RECOLECCION_ASIGNADA", repartidor_id="rep-cmx-01")

    assert _cancelar(cliente, guia).status_code == 200


def test_no_se_puede_cancelar_si_el_repartidor_ya_lo_recolecto(cliente, como):
    guia = crear_envio_confirmado(cliente)
    avanzar(como("OPERADOR_SUCURSAL", "op-cmx-01"), guia, "RECOLECCION_ASIGNADA", repartidor_id="rep-cmx-01")
    avanzar(como("REPARTIDOR", "rep-cmx-01"), guia, "RECOLECTADO")

    respuesta = _cancelar(cliente, guia)

    assert respuesta.status_code == 409
    envio = Envio.objects.get(guia=guia)
    assert envio.estado == "CONFIRMADO"
    assert Transaccion.objects.get(id=envio.transaccion_id).estado == Transaccion.Estado.CAPTURADA


def test_entrega_en_sucursal_se_cancela_solo_antes_de_recibirse(cliente, como):
    antes = crear_envio_confirmado(cliente, modalidad="ENTREGA_EN_SUCURSAL")
    despues = crear_envio_confirmado(cliente, modalidad="ENTREGA_EN_SUCURSAL")
    avanzar(como("OPERADOR_SUCURSAL", "op-cmx-01"), despues, "RECIBIDO_EN_SUCURSAL")

    assert _cancelar(cliente, antes).status_code == 200
    assert _cancelar(cliente, despues).status_code == 409


def test_cancelar_dos_veces_es_idempotente(cliente):
    guia = crear_envio_confirmado(cliente)

    assert _cancelar(cliente, guia).status_code == 200
    assert _cancelar(cliente, guia).status_code == 200
    assert (
        Notificacion.objects.filter(guia=guia, tipo="ENVIO_CANCELADO_CLIENTE", destinatario_rol="REMITENTE").count()
        == 1
    )


def test_no_se_puede_cancelar_un_envio_ajeno(cliente, como):
    guia = crear_envio_confirmado(cliente)

    assert _cancelar(como("CLIENTE", "cli-intruso"), guia).status_code == 404
    assert Envio.objects.get(guia=guia).estado == "CONFIRMADO"


def test_reembolso_fallido_queda_pendiente_y_se_concilia(cliente):
    from apps.registro import services

    guia = crear_envio_confirmado(cliente)
    respuesta = cliente.post(f"/api/v1/envios/{guia}/cancelar/", HTTP_X_SIMULAR_FALLA="cobros.reembolsar")

    assert respuesta.status_code == 200
    assert respuesta.json()["reembolso_estado"] == "PENDIENTE"

    services.conciliar(minutos=0)

    envio = Envio.objects.get(guia=guia)
    assert envio.reembolso_estado == "COMPLETADO" and not envio.requiere_conciliacion
    assert Transaccion.objects.get(id=envio.transaccion_id).estado == Transaccion.Estado.REEMBOLSADA
