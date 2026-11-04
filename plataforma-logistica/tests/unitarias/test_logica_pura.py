"""Guías, pasarela simulada, reintentos, fallas simuladas y plantillas."""

from datetime import date

import pytest

from apps.cobros import pasarela
from apps.common import fallas
from apps.common.errores import DatosInvalidos, ServicioNoDisponible, TiempoAgotado
from apps.common.reintentos import con_reintentos
from apps.notificaciones import plantillas
from apps.registro import guias


# --- Guías -------------------------------------------------------------------------
def test_formato_de_guia():
    guia = guias.generar_guia("CMX", "YUC", 2026)
    assert guias.es_guia_valida(guia)
    assert guia.startswith("MX-CMX-YUC-2026-")
    assert len(guia.split("-")[-1]) == 8
    assert not set(guia.split("-")[-1]) & set("ILOU")  # alfabeto sin caracteres ambiguos


def test_guias_no_se_repiten():
    generadas = {guias.generar_guia("JAL", "NLE", 2026) for _ in range(5000)}
    assert len(generadas) == 5000


@pytest.mark.parametrize(
    "invalida", ["", "MX-CDMX-YUC-2026-ABCDEFGH", "MX-CMX-YUC-26-ABCDEFGH", "MX-CMX-YUC-2026-ABCDEFGI"]
)
def test_guias_invalidas(invalida):
    assert not guias.es_guia_valida(invalida)


# --- Pasarela simulada ---------------------------------------------------------------
HOY = date(2026, 11, 3)


def _autorizar(numero, expiracion="12/29", cvv="123"):
    return pasarela.autorizar(numero=numero, expiracion=expiracion, cvv=cvv, hoy=HOY)


def test_tarjeta_aprobada():
    resultado = _autorizar(pasarela.TARJETA_APROBADA)
    assert resultado.aprobada and resultado.codigo_autorizacion.startswith("AUT-")


@pytest.mark.parametrize(
    "numero, codigo",
    [
        (pasarela.TARJETA_DECLINADA, "tarjeta_declinada"),
        (pasarela.TARJETA_FONDOS_INSUFICIENTES, "fondos_insuficientes"),
        (pasarela.TARJETA_EXPIRADA, "tarjeta_expirada"),
        ("4242424242424241", "numero_invalido"),  # falla Luhn
    ],
)
def test_tarjetas_rechazadas(numero, codigo):
    resultado = _autorizar(numero)
    assert not resultado.aprobada and resultado.codigo == codigo


def test_tarjeta_vencida_por_fecha():
    assert _autorizar(pasarela.TARJETA_APROBADA, expiracion="10/26").codigo == "tarjeta_expirada"
    assert _autorizar(pasarela.TARJETA_APROBADA, expiracion="11/26").aprobada  # vence a fin de mes


def test_pasarela_que_no_responde():
    with pytest.raises(TiempoAgotado):
        _autorizar(pasarela.TARJETA_TIEMPO_AGOTADO)


# --- Reintentos -----------------------------------------------------------------------
def test_reintenta_fallas_transitorias_y_luego_tiene_exito():
    llamadas = []

    def inestable():
        llamadas.append(1)
        if len(llamadas) < 3:
            raise ServicioNoDisponible("caído")
        return "ok"

    esperas = []
    assert con_reintentos(inestable, intentos=3, espera_base_s=0.1, dormir=esperas.append) == "ok"
    assert len(llamadas) == 3
    assert len(esperas) == 2 and esperas[1] > esperas[0] * 0.5  # retroceso exponencial con jitter


def test_agota_los_intentos_y_propaga_el_error():
    llamadas = []

    def siempre_falla():
        llamadas.append(1)
        raise ServicioNoDisponible("caído")

    with pytest.raises(ServicioNoDisponible):
        con_reintentos(siempre_falla, intentos=3, espera_base_s=0, dormir=lambda s: None)
    assert len(llamadas) == 3


def test_no_reintenta_errores_de_negocio():
    llamadas = []

    def datos_malos():
        llamadas.append(1)
        raise DatosInvalidos("peso inválido")

    with pytest.raises(DatosInvalidos):
        con_reintentos(datos_malos, intentos=3, dormir=lambda s: None)
    assert len(llamadas) == 1


# --- Fallas simuladas -------------------------------------------------------------------
def test_fallas_simuladas_solo_dentro_del_contexto():
    fallas.verificar("gestion.registrar")  # inactiva: no pasa nada
    with fallas.simular("gestion.registrar"):
        with pytest.raises(ServicioNoDisponible):
            fallas.verificar("gestion.registrar")
        fallas.verificar("cobros.capturar")  # otro punto sigue sano
    fallas.verificar("gestion.registrar")


def test_punto_de_falla_desconocido():
    with pytest.raises(ValueError):
        with fallas.simular("inventado"):
            pass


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
