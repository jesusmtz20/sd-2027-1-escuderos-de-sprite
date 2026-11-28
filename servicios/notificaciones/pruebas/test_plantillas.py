"""Plantillas y elección de canal (lógica pura)."""

from notificaciones import plantillas


# --- Plantillas de notificación ------------------------------------------------------------
def test_plantilla_con_datos_faltantes_no_truena():
    asunto, mensaje = plantillas.renderizar(
        plantillas.DIRECTAS["PAGO_RECHAZADO"]["REMITENTE"], {"motivo": "Sin fondos."}
    )
    assert "Sin fondos." in mensaje and "No se generó número de guía" in mensaje
    assert asunto == "No pudimos procesar tu pago"


def test_canal_segun_contacto():
    assert plantillas.canal_para({"email": "a@b.mx", "telefono": "5512345678"}) == ("EMAIL", "a@b.mx")
    assert plantillas.canal_para({"email": "", "telefono": "5512345678"}) == ("SMS", "5512345678")
    assert plantillas.canal_para({}) is None
