"""API interna (la usa Registro) y entrega de eventos por el outbox."""

from datetime import timedelta

import pytest
from django.utils import timezone

from gestion_detalles import clientes, outbox
from gestion_detalles.models import EnvioOperativo, MensajeOutbox
from logistica_comun.errores import ServicioNoDisponible

pytestmark = pytest.mark.django_db


# --- API interna --------------------------------------------------------------------------
def test_registrar_es_idempotente(interno, registrar):
    guia = registrar()
    envio = EnvioOperativo.objects.get(guia=guia)
    datos = {
        "envio_id": str(envio.envio_id),
        "guia": guia,
        "modalidad": envio.modalidad,
        "servicio": "ESTANDAR",
        "origen_estado": "CMX",
        "origen_ciudad": "Ciudad de México",
        "destino_estado": "YUC",
        "destino_ciudad": "Mérida",
        "peso_facturable_kg": "3.5",
        "region": "CENTRO",
    }

    assert interno.post("/interno/envios/", datos, format="json").status_code == 201
    assert EnvioOperativo.objects.count() == 1


def test_falla_simulada_al_registrar(interno):
    respuesta = interno.post("/interno/envios/", {}, format="json", HTTP_X_SIMULAR_FALLA="gestion.registrar")

    assert respuesta.status_code == 503


def test_cancelar_por_cliente_solo_antes_de_tener_el_paquete(interno, registrar, como):
    cancelable = registrar()
    recolectado = registrar()
    como("OPERADOR_SUCURSAL", "op-cmx-01").post(
        f"/api/v1/operaciones/envios/{recolectado}/eventos/",
        {"estado": "RECOLECCION_ASIGNADA", "repartidor_id": "rep-cmx-01"},
        format="json",
    )
    como("REPARTIDOR", "rep-cmx-01").post(
        f"/api/v1/operaciones/envios/{recolectado}/eventos/", {"estado": "RECOLECTADO"}, format="json"
    )

    ok = interno.post(f"/interno/envios/{cancelable}/cancelar-por-cliente/", {"cliente_id": "cli-1"}, format="json")
    no = interno.post(f"/interno/envios/{recolectado}/cancelar-por-cliente/", {"cliente_id": "cli-1"}, format="json")

    assert ok.status_code == 200 and ok.json()["estado"] == "CANCELADO"
    assert no.status_code == 409 and no.json()["error"] == "transicion_no_permitida"


def test_cancelar_por_sistema_un_envio_que_nunca_llego(interno):
    respuesta = interno.post(
        "/interno/envios/MX-CMX-YUC-2026-NOLLEGO1/cancelar-por-sistema/", {"motivo": "Compensación"}, format="json"
    )

    assert respuesta.status_code == 200
    assert respuesta.json() == {"envio": None}


def test_estado_interno(interno, registrar):
    guia = registrar()

    assert interno.get(f"/interno/envios/{guia}/estado/").json()["estado"] == "CONFIRMADO"
    assert interno.get("/interno/envios/MX-CMX-YUC-2026-NOEXISTE/estado/").status_code == 404


def test_api_interna_exige_token(anonimo):
    assert anonimo.post("/interno/envios/", {}, format="json").status_code == 401


# --- Outbox --------------------------------------------------------------------------------
@pytest.fixture
def destinos(monkeypatch):
    """Monitoreo y Notificaciones simulados; se pueden 'apagar'."""
    estado = {"caidos": set(), "monitoreo": [], "notificaciones": []}

    def publicador(nombre):
        def publicar(payload):
            if nombre in estado["caidos"]:
                raise ServicioNoDisponible(f"{nombre} no está disponible.")
            estado[nombre].append(payload["evento_id"])
            return True

        return publicar

    monkeypatch.setattr(clientes, "publicar_evento_monitoreo", publicador("monitoreo"))
    monkeypatch.setattr(clientes, "publicar_evento_notificaciones", publicador("notificaciones"))
    return estado


def test_entrega_a_ambos_destinos(registrar, destinos):
    registrar()

    assert outbox.procesar_lote() == {"procesados": 1, "fallidos": 0}
    mensaje = MensajeOutbox.objects.get()
    assert mensaje.procesado_en is not None
    assert sorted(mensaje.entregado_a) == ["monitoreo", "notificaciones"]
    assert len(destinos["monitoreo"]) == len(destinos["notificaciones"]) == 1


def test_un_destino_caido_no_bloquea_al_otro(registrar, destinos):
    registrar()
    destinos["caidos"].add("notificaciones")

    ahora = timezone.now()
    assert outbox.procesar_lote(ahora=ahora) == {"procesados": 0, "fallidos": 1}

    mensaje = MensajeOutbox.objects.get()
    assert mensaje.entregado_a == ["monitoreo"]  # Monitoreo sí lo recibió
    assert mensaje.procesado_en is None
    assert "notificaciones" in mensaje.ultimo_error
    assert mensaje.proximo_intento_en == ahora + timedelta(seconds=5)

    # Antes de que pase la espera, no se reintenta (no se bombardea al servicio caído)
    assert outbox.procesar_lote(ahora=ahora + timedelta(seconds=1)) == {"procesados": 0, "fallidos": 0}

    # Notificaciones vuelve: solo se le entrega a él; Monitoreo no lo recibe repetido
    destinos["caidos"].clear()
    assert outbox.procesar_lote(ahora=ahora + timedelta(seconds=6)) == {"procesados": 1, "fallidos": 0}
    assert len(destinos["monitoreo"]) == 1
    assert len(destinos["notificaciones"]) == 1


@pytest.mark.parametrize("intentos, segundos", [(1, 5), (2, 10), (3, 20), (4, 40), (5, 60), (12, 60)])
def test_espera_creciente_con_tope(intentos, segundos):
    assert outbox.espera_para(intentos) == timedelta(seconds=segundos)


def test_payload_no_expone_al_repartidor(registrar, como):
    guia = registrar()
    como("OPERADOR_SUCURSAL", "op-cmx-01").post(
        f"/api/v1/operaciones/envios/{guia}/eventos/",
        {"estado": "RECOLECCION_ASIGNADA", "repartidor_id": "rep-cmx-01"},
        format="json",
    )

    payload = MensajeOutbox.objects.get(payload__estado="RECOLECCION_ASIGNADA").payload

    assert "rep-cmx-01" not in str(payload)
    assert payload["ubicacion"]["ciudad"] == "Ciudad de México"
