"""Flujo operativo del paquete y reglas de quién puede hacer qué (Gestión de detalles)."""

import pytest

from apps.gestion_detalles.models import EnvioOperativo, EventoEnvio
from apps.notificaciones.models import Notificacion

from .utilidades import avanzar, crear_envio_confirmado, procesar_outbox

pytestmark = pytest.mark.django_db(databases="__all__")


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


def test_flujo_completo_con_recoleccion_a_domicilio(cliente, personal, anonimo):
    guia = crear_envio_confirmado(cliente)  # CMX → YUC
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
    assert EventoEnvio.objects.filter(envio__guia=guia).count() == 8  # alta + 7 avances

    procesar_outbox()
    rastreo = anonimo.get(f"/api/v1/monitoreo/{guia}/").json()
    assert rastreo["estado"] == "ENTREGADO"
    assert len(rastreo["historial"]) == 8
    assert "Carlos Pérez" in rastreo["historial"][-1]["descripcion"]
    assert Notificacion.objects.filter(guia=guia, tipo="ENTREGADO").count() == 2  # remitente y destinatario


def test_flujo_entrega_en_sucursal_mismo_estado(cliente, personal):
    guia = crear_envio_confirmado(cliente, modalidad="ENTREGA_EN_SUCURSAL", destino_estado="CMX")

    assert avanzar(personal["op_cmx"], guia, "RECIBIDO_EN_SUCURSAL").status_code == 201
    # Origen y destino comparten sucursal: no hay tránsito entre sucursales
    assert avanzar(personal["op_cmx"], guia, "EN_TRANSITO").status_code == 409
    assert avanzar(personal["op_cmx"], guia, "EN_REPARTO", repartidor_id="rep-cmx-02").status_code == 201
    assert avanzar(personal["rep_cmx2"], guia, "ENTREGADO", recibido_por="Recepción").status_code == 201


def test_entrega_en_sucursal_no_pasa_por_recoleccion(cliente, personal):
    guia = crear_envio_confirmado(cliente, modalidad="ENTREGA_EN_SUCURSAL")

    respuesta = avanzar(personal["op_cmx"], guia, "RECOLECCION_ASIGNADA", repartidor_id="rep-cmx-01")

    assert respuesta.status_code == 409


# --- Permisos ----------------------------------------------------------------------------------
def test_cliente_no_puede_operar(cliente):
    guia = crear_envio_confirmado(cliente)

    respuesta = avanzar(cliente, guia, "RECOLECCION_ASIGNADA", repartidor_id="rep-cmx-01")

    assert respuesta.status_code == 403
    assert EnvioOperativo.objects.get(guia=guia).estado == "CONFIRMADO"


def test_operador_de_destino_no_ejecuta_acciones_de_origen(cliente, personal):
    guia = crear_envio_confirmado(cliente)

    respuesta = avanzar(personal["op_yuc"], guia, "RECOLECCION_ASIGNADA", repartidor_id="rep-yuc-01")

    assert respuesta.status_code == 403


def test_operador_ajeno_no_ve_el_envio(cliente, personal):
    guia = crear_envio_confirmado(cliente)

    assert avanzar(personal["op_jal"], guia, "RECOLECCION_ASIGNADA", repartidor_id="rep-jal-01").status_code == 404
    assert personal["op_jal"].get(f"/api/v1/operaciones/envios/{guia}/").status_code == 404


def test_solo_el_repartidor_asignado_recolecta(cliente, personal):
    guia = crear_envio_confirmado(cliente)
    avanzar(personal["op_cmx"], guia, "RECOLECCION_ASIGNADA", repartidor_id="rep-cmx-01")

    assert avanzar(personal["rep_cmx2"], guia, "RECOLECTADO").status_code == 404
    assert avanzar(personal["rep_cmx"], guia, "RECOLECTADO").status_code == 201


def test_repartidor_no_puede_hacer_acciones_de_operador(cliente, personal):
    guia = crear_envio_confirmado(cliente)
    avanzar(personal["op_cmx"], guia, "RECOLECCION_ASIGNADA", repartidor_id="rep-cmx-01")
    avanzar(personal["rep_cmx"], guia, "RECOLECTADO")

    respuesta = avanzar(personal["rep_cmx"], guia, "RECIBIDO_EN_SUCURSAL")

    assert respuesta.status_code == 403


@pytest.mark.parametrize(
    "estado, extra, codigo",
    [
        ("ENTREGADO", {}, 409),  # salto de estados
        ("RECOLECCION_ASIGNADA", {}, 400),  # falta repartidor_id
        ("RECOLECCION_ASIGNADA", {"repartidor_id": "rep-yuc-01"}, 400),  # repartidor de otra sucursal
        ("RECOLECCION_ASIGNADA", {"repartidor_id": "op-cmx-01"}, 400),  # no es repartidor
    ],
)
def test_validaciones_de_transicion(cliente, personal, estado, extra, codigo):
    guia = crear_envio_confirmado(cliente)

    assert avanzar(personal["op_cmx"], guia, estado, **extra).status_code == codigo


@pytest.mark.parametrize(
    "rol, identificador",
    [("OPERADOR_SUCURSAL", "op-fantasma"), ("REPARTIDOR", "op-cmx-01")],  # no existe / rol que no le corresponde
)
def test_empleado_no_registrado_o_rol_falso(cliente, como, rol, identificador):
    guia = crear_envio_confirmado(cliente)

    respuesta = avanzar(como(rol, identificador), guia, "RECOLECCION_ASIGNADA", repartidor_id="rep-cmx-01")

    assert respuesta.status_code == 403


# --- Incidencias ---------------------------------------------------------------------------------
def test_incidencia_en_recoleccion_y_reprogramacion(cliente, personal):
    guia = crear_envio_confirmado(cliente)
    avanzar(personal["op_cmx"], guia, "RECOLECCION_ASIGNADA", repartidor_id="rep-cmx-01")

    assert avanzar(personal["rep_cmx"], guia, "INCIDENCIA").status_code == 400  # falta el tipo
    assert avanzar(personal["rep_cmx"], guia, "INCIDENCIA", tipo_incidencia="CLIENTE_NO_DISPONIBLE").status_code == 201
    assert avanzar(personal["op_cmx"], guia, "RECOLECTADO").status_code == 409  # debe resolverse primero
    assert avanzar(personal["op_cmx"], guia, "CONFIRMADO").status_code == 201  # se reprograma

    envio = EnvioOperativo.objects.get(guia=guia)
    assert envio.estado == "CONFIRMADO" and envio.repartidor is None
    assert avanzar(personal["op_cmx"], guia, "RECOLECCION_ASIGNADA", repartidor_id="rep-cmx-02").status_code == 201


def test_entrega_fallida_regresa_a_sucursal(cliente, personal):
    guia = crear_envio_confirmado(cliente, modalidad="ENTREGA_EN_SUCURSAL")
    for quien, estado, extra in [
        ("op_cmx", "RECIBIDO_EN_SUCURSAL", {}),
        ("op_cmx", "EN_TRANSITO", {}),
        ("op_yuc", "EN_SUCURSAL_DESTINO", {}),
        ("op_yuc", "EN_REPARTO", {"repartidor_id": "rep-yuc-01"}),
        ("rep_yuc", "INCIDENCIA", {"tipo_incidencia": "DESTINATARIO_AUSENTE"}),
        ("op_yuc", "EN_SUCURSAL_DESTINO", {}),
    ]:
        assert avanzar(personal[quien], guia, estado, **extra).status_code == 201, estado


# --- Consultas ---------------------------------------------------------------------------------
def test_repartidor_ve_solo_lo_que_necesita(cliente, personal):
    guia = crear_envio_confirmado(cliente)
    avanzar(personal["op_cmx"], guia, "RECOLECCION_ASIGNADA", repartidor_id="rep-cmx-01")

    detalle = personal["rep_cmx"].get(f"/api/v1/operaciones/envios/{guia}/").json()

    assert detalle["datos_logisticos"]["disponible"] is True
    assert "Insurgentes" in detalle["datos_logisticos"]["recoleccion"]["direccion"]
    assert "entrega" not in detalle["datos_logisticos"]  # aún no le toca entregar
    assert [e["guia"] for e in personal["rep_cmx"].get("/api/v1/operaciones/envios/").json()] == [guia]
    assert personal["rep_cmx2"].get("/api/v1/operaciones/envios/").json() == []


def test_operador_lista_envios_de_su_sucursal_y_sus_repartidores(cliente, personal):
    guia = crear_envio_confirmado(cliente)

    assert [e["guia"] for e in personal["op_cmx"].get("/api/v1/operaciones/envios/").json()] == [guia]
    assert [e["guia"] for e in personal["op_yuc"].get("/api/v1/operaciones/envios/").json()] == [guia]
    assert personal["op_jal"].get("/api/v1/operaciones/envios/").json() == []
    repartidores = {r["identificador"] for r in personal["op_cmx"].get("/api/v1/operaciones/repartidores/").json()}
    assert repartidores == {"rep-cmx-01", "rep-cmx-02"}
