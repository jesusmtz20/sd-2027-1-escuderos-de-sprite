"""Pasarela de pagos simulada (lógica pura)."""

from datetime import date

import pytest

from cobros import pasarela
from logistica_comun.errores import TiempoAgotado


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
