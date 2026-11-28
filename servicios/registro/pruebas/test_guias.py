"""Formato y unicidad del número de guía (lógica pura)."""

import pytest

from registro import guias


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
