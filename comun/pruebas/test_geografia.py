"""Catálogo de estados, regiones y zonas tarifarias."""

import pytest

from logistica_comun import geografia


# --- Geografía ---------------------------------------------------------------
def test_hay_32_estados_y_todos_tienen_region():
    assert len(geografia.ESTADOS) == 32
    assert {e for estados in geografia.REGIONES.values() for e in estados} == set(geografia.ESTADOS)


@pytest.mark.parametrize(
    "entrada, esperado",
    [("YUC", "YUC"), ("yuc", "YUC"), ("CDMX", "CMX"), ("Yucatán", "YUC"), ("nuevo leon", "NLE"), ("EdoMex", "MEX")],
)
def test_normalizar_estado(entrada, esperado):
    assert geografia.normalizar_estado(entrada) == esperado


def test_estado_desconocido():
    with pytest.raises(ValueError):
        geografia.normalizar_estado("Texas")


@pytest.mark.parametrize(
    "origen, destino, zona",
    [
        ("CMX", "CMX", 1),  # mismo estado
        ("CMX", "PUE", 2),  # misma región (centro)
        ("CMX", "JAL", 3),  # centro ↔ occidente colindan
        ("CMX", "YUC", 3),  # centro ↔ sureste colindan
        ("BCN", "YUC", 4),  # noroeste ↔ sureste no colindan
        ("SON", "CHP", 4),
    ],
)
def test_zonas(origen, destino, zona):
    assert geografia.calcular_zona(origen, destino) == zona
    assert geografia.calcular_zona(destino, origen) == zona  # simétrica
