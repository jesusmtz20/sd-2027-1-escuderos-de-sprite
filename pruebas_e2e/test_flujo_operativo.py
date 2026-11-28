"""
Flujo operativo completo y consistencia eventual del rastreo, de punta a punta:
Gestión de detalles → (outbox) → Monitoreo y Notificaciones.
"""

import json

from apoyo import Api, avanzar, cliente_nuevo, crear_confirmado, esperar, operador, repartidor


def _rastreo(guia):
    return Api().get(f"/api/v1/monitoreo/{guia}/")


def test_recoleccion_a_domicilio_hasta_la_entrega():
    cliente = cliente_nuevo()
    guia = crear_confirmado(cliente)["guia"]  # CDMX → Mérida
    pasos = [
        (operador("cmx"), "RECOLECCION_ASIGNADA", {"repartidor_id": "rep-cmx-01"}),
        (repartidor("cmx"), "RECOLECTADO", {}),
        (operador("cmx"), "RECIBIDO_EN_SUCURSAL", {}),
        (operador("cmx"), "EN_TRANSITO", {}),
        (operador("yuc"), "EN_SUCURSAL_DESTINO", {}),
        (operador("yuc"), "EN_REPARTO", {"repartidor_id": "rep-yuc-01"}),
        (repartidor("yuc"), "ENTREGADO", {"recibido_por": "Carlos Pérez"}),
    ]
    for api, estado, extra in pasos:
        respuesta = avanzar(api, guia, estado, **extra)
        assert respuesta.status_code == 201, (estado, respuesta.text)

    # Consistencia eventual: Monitoreo se pone al día en segundos, no al instante.
    rastreo = esperar(
        lambda: (r := _rastreo(guia)).status_code == 200 and r.json()["estado"] == "ENTREGADO" and r.json(),
        descripcion="que el rastreo muestre ENTREGADO",
    )
    assert len(rastreo["historial"]) == 8  # alta + 7 avances
    assert "Carlos Pérez" in rastreo["historial"][-1]["descripcion"]

    avisos = esperar(
        lambda: [
            a for a in cliente.get("/api/v1/notificaciones/", params={"guia": guia}).json() if a["tipo"] == "ENTREGADO"
        ],
        descripcion="el aviso de entrega",
    )
    assert {a["destinatario_rol"] for a in avisos} == {"REMITENTE", "DESTINATARIO"}


def test_el_repartidor_obtiene_el_domicilio_desde_registro():
    """Gestión pide los datos personales a Registro (su dueño) solo cuando el repartidor los necesita."""
    guia = crear_confirmado(cliente_nuevo())["guia"]
    avanzar(operador("cmx"), guia, "RECOLECCION_ASIGNADA", repartidor_id="rep-cmx-01")

    detalle = repartidor("cmx").get(f"/api/v1/operaciones/envios/{guia}/").json()

    assert detalle["datos_logisticos"]["disponible"] is True
    assert "Insurgentes" in detalle["datos_logisticos"]["recoleccion"]["direccion"]
    assert "entrega" not in detalle["datos_logisticos"]


def test_el_rastreo_publico_no_expone_datos_internos():
    guia = crear_confirmado(cliente_nuevo())["guia"]
    avanzar(operador("cmx"), guia, "RECOLECCION_ASIGNADA", repartidor_id="rep-cmx-01")

    cuerpo = esperar(
        lambda: (r := _rastreo(guia)).status_code == 200 and r.json()["estado"] == "RECOLECCION_ASIGNADA" and r.json(),
        descripcion="que el rastreo muestre la recolección",
    )
    texto = json.dumps(cuerpo, ensure_ascii=False)
    for privado in ("rep-cmx-01", "op-cmx-01", "Ana Torres", "ana@example.com", "5512345678", "Insurgentes"):
        assert privado not in texto


def test_reglas_de_permisos_entre_servicios():
    guia = crear_confirmado(cliente_nuevo())["guia"]

    assert avanzar(cliente_nuevo(), guia, "RECOLECTADO").status_code == 403  # un cliente no opera
    assert avanzar(operador("yuc"), guia, "RECOLECCION_ASIGNADA", repartidor_id="rep-yuc-01").status_code == 403
    assert operador("jal").get(f"/api/v1/operaciones/envios/{guia}/").status_code == 404  # otra sucursal
    assert avanzar(operador("cmx"), guia, "ENTREGADO").status_code == 409  # salto de estados


def test_cancelacion_segun_quien_tiene_el_paquete():
    cliente = cliente_nuevo()
    antes = crear_confirmado(cliente)["guia"]
    despues = crear_confirmado(cliente)["guia"]
    avanzar(operador("cmx"), despues, "RECOLECCION_ASIGNADA", repartidor_id="rep-cmx-01")
    avanzar(repartidor("cmx"), despues, "RECOLECTADO")

    cancelado = cliente.post(f"/api/v1/envios/{antes}/cancelar/")
    assert cancelado.status_code == 200, cancelado.text
    assert cancelado.json()["reembolso_estado"] == "COMPLETADO"

    # Gestión decide (es la fuente de verdad) y su 409 llega al cliente a través de Registro
    rechazado = cliente.post(f"/api/v1/envios/{despues}/cancelar/")
    assert rechazado.status_code == 409
    assert rechazado.json()["error"] == "transicion_no_permitida"
