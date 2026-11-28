"""Reintentos con retroceso exponencial y fallas simuladas."""

import pytest

from logistica_comun import fallas
from logistica_comun.errores import DatosInvalidos, ServicioNoDisponible
from logistica_comun.reintentos import con_reintentos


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
