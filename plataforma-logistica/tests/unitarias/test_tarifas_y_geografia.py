from decimal import Decimal as D

import pytest

from apps.cobros import tarifas
from apps.cobros.semillas import RECARGOS, TARIFAS
from apps.common import geografia
from apps.common.errores import DatosInvalidos


def _recargos():
    return {c: tarifas.Recargo(porcentaje=p, monto_fijo=f, minimo=m) for c, (_, p, f, m) in RECARGOS.items()}


def _tarifa(servicio, zona):
    base, kg, dias = TARIFAS[(servicio, zona)]
    return tarifas.TarifaZona(base, kg, dias)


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


# --- Pesos -----------------------------------------------------------------------
def test_peso_volumetrico_y_facturable():
    caja_ligera_grande = tarifas.Paquete(D("2"), D("50"), D("40"), D("30"))  # 60 000 cm³ / 5000 = 12 kg
    assert tarifas.peso_volumetrico(caja_ligera_grande) == D("12.000")
    assert tarifas.peso_facturable(caja_ligera_grande) == D("12.0")

    pesada_chica = tarifas.Paquete(D("3.2"), D("20"), D("20"), D("10"))  # volumétrico 0.8 kg
    assert tarifas.peso_facturable(pesada_chica) == D("3.5")  # se redondea al siguiente medio kilo

    sobre = tarifas.Paquete(D("0.2"), D("30"), D("20"), D("1"))
    assert tarifas.peso_facturable(sobre) == D("1.0")  # mínimo 1 kg


@pytest.mark.parametrize("campo, valor", [("peso_kg", D("71")), ("largo_cm", D("121")), ("alto_cm", D("0"))])
def test_paquete_fuera_de_limites(campo, valor):
    datos = {"peso_kg": D("1"), "largo_cm": D("10"), "ancho_cm": D("10"), "alto_cm": D("10"), campo: valor}
    with pytest.raises(DatosInvalidos):
        tarifas.validar_paquete(tarifas.Paquete(**datos))


# --- Cotización completa -----------------------------------------------------------
def test_cotizacion_estandar_zona3_con_recoleccion():
    # 3.2 kg reales → 3.5 kg facturables; zona 3 estándar: 185 + 28 × 2.5 = 255
    cotizacion = tarifas.calcular_cotizacion(
        zona=3,
        servicio="ESTANDAR",
        paquete=tarifas.Paquete(D("3.2"), D("30"), D("20"), D("15")),
        tarifa=_tarifa("ESTANDAR", 3),
        recargos=_recargos(),
        recoleccion_domicilio=True,
    )
    d = cotizacion["desglose"]
    assert d["flete"] == "255.00"
    assert d["recargo_combustible"] == "38.25"  # 15 %
    assert d["recoleccion_domicilio"] == "65.00"
    assert d["seguro"] == "0.00"
    assert d["subtotal"] == "358.25"
    assert d["iva"] == "57.32"
    assert cotizacion["total"] == "415.57"
    assert cotizacion["peso_facturable_kg"] == "3.5"
    assert cotizacion["dias_habiles_estimados"] == 4


def test_seguro_respeta_minimo_y_porcentaje():
    base = dict(
        zona=1,
        servicio="EXPRESS",
        paquete=tarifas.Paquete(D("1"), D("10"), D("10"), D("10")),
        tarifa=_tarifa("EXPRESS", 1),
        recargos=_recargos(),
        recoleccion_domicilio=False,
    )
    assert tarifas.calcular_cotizacion(**base, valor_declarado=D("500"))["desglose"]["seguro"] == "30.00"  # mínimo
    assert tarifas.calcular_cotizacion(**base, valor_declarado=D("10000"))["desglose"]["seguro"] == "150.00"  # 1.5 %


def test_express_cuesta_mas_que_estandar():
    comun = dict(
        zona=2,
        paquete=tarifas.Paquete(D("5"), D("30"), D("30"), D("30")),
        recargos=_recargos(),
        recoleccion_domicilio=False,
    )
    estandar = tarifas.calcular_cotizacion(servicio="ESTANDAR", tarifa=_tarifa("ESTANDAR", 2), **comun)
    express = tarifas.calcular_cotizacion(servicio="EXPRESS", tarifa=_tarifa("EXPRESS", 2), **comun)
    assert D(express["total"]) > D(estandar["total"])
