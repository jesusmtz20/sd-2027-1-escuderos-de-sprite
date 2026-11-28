"""
Pasarela de pagos SIMULADA (lógica pura, sin Django).

Usa tarjetas de prueba con resultados fijos, como los entornos sandbox de
Stripe o Conekta, para poder demostrar cada criterio de aceptación:

  4242 4242 4242 4242  → aprobada
  4000 0000 0000 0002  → rechazada (tarjeta declinada)
  4000 0000 0000 9995  → rechazada (fondos insuficientes)
  4000 0000 0000 0069  → rechazada (tarjeta expirada)
  4000 0000 0000 0119  → la pasarela no responde (tiempo agotado)

Cualquier otro número que pase la validación de Luhn y no esté vencido se aprueba.
"""

import secrets
from dataclasses import dataclass
from datetime import date

from logistica_comun.errores import TiempoAgotado

TARJETA_APROBADA = "4242424242424242"
TARJETA_DECLINADA = "4000000000000002"
TARJETA_FONDOS_INSUFICIENTES = "4000000000009995"
TARJETA_EXPIRADA = "4000000000000069"
TARJETA_TIEMPO_AGOTADO = "4000000000000119"

_RECHAZOS = {
    TARJETA_DECLINADA: ("tarjeta_declinada", "El banco emisor declinó la tarjeta."),
    TARJETA_FONDOS_INSUFICIENTES: ("fondos_insuficientes", "La tarjeta no tiene fondos suficientes."),
    TARJETA_EXPIRADA: ("tarjeta_expirada", "La tarjeta está vencida."),
}


@dataclass(frozen=True)
class ResultadoAutorizacion:
    aprobada: bool
    codigo: str
    mensaje: str
    codigo_autorizacion: str = ""


def luhn_valido(numero: str) -> bool:
    if not numero.isdigit() or not 13 <= len(numero) <= 19:
        return False
    total = 0
    for posicion, digito in enumerate(int(d) for d in reversed(numero)):
        if posicion % 2 == 1:
            digito *= 2
            if digito > 9:
                digito -= 9
        total += digito
    return total % 10 == 0


def _vencida(expiracion: str, hoy: date) -> bool:
    mes, anio = expiracion.split("/")
    mes, anio = int(mes), 2000 + int(anio)
    return (anio, mes) < (hoy.year, hoy.month)


def autorizar(*, numero: str, expiracion: str, cvv: str, hoy: date | None = None) -> ResultadoAutorizacion:
    """Solicita una preautorización (retención de fondos). Lanza TiempoAgotado si la pasarela no responde."""
    hoy = hoy or date.today()
    numero = numero.replace(" ", "").replace("-", "")

    if not luhn_valido(numero):
        return ResultadoAutorizacion(False, "numero_invalido", "El número de tarjeta no es válido.")
    if not cvv.isdigit() or len(cvv) not in (3, 4):
        return ResultadoAutorizacion(False, "cvv_invalido", "El código de seguridad no es válido.")
    if numero == TARJETA_TIEMPO_AGOTADO:
        raise TiempoAgotado("La pasarela de pagos no respondió a tiempo.")
    if numero in _RECHAZOS:
        codigo, mensaje = _RECHAZOS[numero]
        return ResultadoAutorizacion(False, codigo, mensaje)
    try:
        if _vencida(expiracion, hoy):
            return ResultadoAutorizacion(False, "tarjeta_expirada", "La tarjeta está vencida.")
    except (ValueError, AttributeError):
        return ResultadoAutorizacion(False, "expiracion_invalida", "La fecha de expiración debe tener formato MM/AA.")

    return ResultadoAutorizacion(True, "aprobada", "Preautorización aprobada.", f"AUT-{secrets.token_hex(4).upper()}")
