"""Flujo operativo del paquete y reglas de quién puede hacer qué."""

import pytest

from gestion_detalles.models import EnvioOperativo, EventoEnvio, MensajeOutbox

pytestmark = pytest.mark.django_db


@pytest.fixture
def personal(como):
    return {
        "op_cmx": como("OPERADOR_SUCURSAL", "op-cmx-01"),
        "rep_cmx": como("REPARTIDOR", "rep-cmx-01"),
        "rep_cmx2": como("REPARTIDOR", "rep-cmx-02"),
        "op_yuc": como("OPERADOR_SUCURSAL", "op-yuc-01"),
        "rep_yuc": como("REPARTIDOR", "rep-yuc-01"),
        "op_jal": como("OPERADOR_SUCURSAL", "op-jal-01"),
    }


def avanzar(api, guia, estado, **extra):
    return api.post(f"/api/v1/operaciones/envios/{guia}/eventos/", {"estado": estado, **extra}, format="json")


def test_flujo_completo_con_recoleccion(registrar, personal):
    guia = registrar()  # CMX → YUC
    pasos = [
        ("op_cmx", "RECOLECCION_ASIGNADA", {"repartidor_id": "rep-cmx-01"}),
        ("rep_cmx", "RECOLECTADO", {}),
        ("op_cmx", "RECIBIDO_EN_SUCURSAL", {}),
        ("op_cmx", "EN_TRANSITO", {}),
        ("op_yuc", "EN_SUCURSAL_DESTINO", {}),
        ("op_yuc", "EN_REPARTO", {"repartidor_id": "rep-yuc-01"}),
        ("rep_yuc", "ENTREGADO", {"recibido_por": "Carlos Pérez"}),
    ]
    for quien, estado, extra in pasos:
        respuesta = avanzar(personal[quien], guia, estado, **extra)
        assert respuesta.status_code == 201, (quien, estado, respuesta.json())

    assert EnvioOperativo.objects.get(guia=guia).estado == "ENTREGADO"
    # Cada cambio deja evento en bitácora Y mensaje en el outbox (misma transacción)
    assert EventoEnvio.objects.filter(envio__guia=guia).count() == 8
    assert MensajeOutbox.objects.filter(payload__guia=guia).count() == 8


def test_entrega_en_sucursal_mismo_estado(registrar, personal):
    guia = registrar(destino="CMX", modalidad="ENTREGA_EN_SUCURSAL")

    assert avanzar(personal["op_cmx"], guia, "RECIBIDO_EN_SUCURSAL").status_code == 201
    assert avanzar(personal["op_cmx"], guia, "EN_TRANSITO").status_code == 409
    assert avanzar(personal["op_cmx"], guia, "EN_REPARTO", repartidor_id="rep-cmx-02").status_code == 201
    assert avanzar(personal["rep_cmx2"], guia, "ENTREGADO", recibido_por="Recepción").status_code == 201


def test_cliente_no_puede_operar(registrar, cliente):
    guia = registrar()

    assert avanzar(cliente, guia, "RECOLECCION_ASIGNADA", repartidor_id="rep-cmx-01").status_code == 403


def test_operador_de_destino_no_hace_acciones_de_origen(registrar, personal):
    assert (
        avanzar(personal["op_yuc"], registrar(), "RECOLECCION_ASIGNADA", repartidor_id="rep-yuc-01").status_code == 403
    )


def test_operador_ajeno_no_ve_el_envio(registrar, personal):
    guia = registrar()

    assert avanzar(personal["op_jal"], guia, "RECOLECCION_ASIGNADA", repartidor_id="rep-jal-01").status_code == 404
    assert personal["op_jal"].get(f"/api/v1/operaciones/envios/{guia}/").status_code == 404


def test_solo_el_repartidor_asignado_recolecta(registrar, personal):
    guia = registrar()
    avanzar(personal["op_cmx"], guia, "RECOLECCION_ASIGNADA", repartidor_id="rep-cmx-01")

    assert avanzar(personal["rep_cmx2"], guia, "RECOLECTADO").status_code == 404
    assert avanzar(personal["rep_cmx"], guia, "RECOLECTADO").status_code == 201


@pytest.mark.parametrize(
    "extra, codigo",
    [
        ({}, 400),  # falta repartidor_id
        ({"repartidor_id": "rep-yuc-01"}, 400),  # repartidor de otra sucursal
        ({"repartidor_id": "op-cmx-01"}, 400),  # no es repartidor
    ],
)
def test_validaciones_al_asignar(registrar, personal, extra, codigo):
    assert avanzar(personal["op_cmx"], registrar(), "RECOLECCION_ASIGNADA", **extra).status_code == codigo


@pytest.mark.parametrize("rol, identificador", [("OPERADOR_SUCURSAL", "op-fantasma"), ("REPARTIDOR", "op-cmx-01")])
def test_empleado_inexistente_o_rol_falso(registrar, como, rol, identificador):
    respuesta = avanzar(como(rol, identificador), registrar(), "RECOLECCION_ASIGNADA", repartidor_id="rep-cmx-01")

    assert respuesta.status_code == 403


def test_incidencia_y_reprogramacion(registrar, personal):
    guia = registrar()
    avanzar(personal["op_cmx"], guia, "RECOLECCION_ASIGNADA", repartidor_id="rep-cmx-01")

    assert avanzar(personal["rep_cmx"], guia, "INCIDENCIA").status_code == 400  # falta el tipo
    assert avanzar(personal["rep_cmx"], guia, "INCIDENCIA", tipo_incidencia="CLIENTE_NO_DISPONIBLE").status_code == 201
    assert avanzar(personal["op_cmx"], guia, "RECOLECTADO").status_code == 409
    assert avanzar(personal["op_cmx"], guia, "CONFIRMADO").status_code == 201
    assert EnvioOperativo.objects.get(guia=guia).repartidor is None


def test_repartidor_ve_solo_el_domicilio_de_su_etapa(registrar, personal):
    guia = registrar()
    avanzar(personal["op_cmx"], guia, "RECOLECCION_ASIGNADA", repartidor_id="rep-cmx-01")

    datos = personal["rep_cmx"].get(f"/api/v1/operaciones/envios/{guia}/").json()["datos_logisticos"]

    assert datos["disponible"] is True
    assert "Insurgentes" in datos["recoleccion"]["direccion"]
    assert "entrega" not in datos


def test_si_registro_esta_caido_el_detalle_se_degrada_sin_fallar(registrar, personal, registro_simulado):
    guia = registrar()
    registro_simulado["caido"] = True

    respuesta = personal["op_cmx"].get(f"/api/v1/operaciones/envios/{guia}/")

    assert respuesta.status_code == 200  # el resto del detalle sigue disponible
    assert respuesta.json()["datos_logisticos"]["disponible"] is False


def test_listados_por_sucursal_y_repartidor(registrar, personal):
    guia = registrar()

    assert [e["guia"] for e in personal["op_cmx"].get("/api/v1/operaciones/envios/").json()] == [guia]
    assert [e["guia"] for e in personal["op_yuc"].get("/api/v1/operaciones/envios/").json()] == [guia]
    assert personal["op_jal"].get("/api/v1/operaciones/envios/").json() == []
    repartidores = {r["identificador"] for r in personal["op_cmx"].get("/api/v1/operaciones/repartidores/").json()}
    assert repartidores == {"rep-cmx-01", "rep-cmx-02"}


def test_sucursales_publicas(anonimo):
    assert len(anonimo.get("/api/v1/operaciones/sucursales/").json()) == 32
