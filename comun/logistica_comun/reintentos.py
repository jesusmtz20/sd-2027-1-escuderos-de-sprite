"""Reintentos con retroceso exponencial y jitter (sin dependencias de Django)."""

import random
import time
from collections.abc import Callable

from .errores import ServicioNoDisponible


def con_reintentos(
    funcion: Callable,
    *args,
    intentos: int = 3,
    espera_base_s: float = 0.2,
    espera_maxima_s: float = 2.0,
    reintentables: tuple = (ServicioNoDisponible,),
    al_reintentar: Callable | None = None,
    dormir: Callable[[float], None] = time.sleep,
    **kwargs,
):
    """
    Ejecuta `funcion(*args, **kwargs)` y la reintenta ante fallas transitorias.

    Solo se reintentan las excepciones de `reintentables`; los errores de negocio
    (pago rechazado, datos inválidos) se propagan de inmediato. Para que reintentar
    sea seguro, la operación llamada debe ser idempotente.
    """
    if intentos < 1:
        raise ValueError("intentos debe ser al menos 1")

    for intento in range(1, intentos + 1):
        try:
            return funcion(*args, **kwargs)
        except reintentables as exc:
            if intento == intentos:
                raise
            if al_reintentar:
                al_reintentar(intento, exc)
            espera = min(espera_maxima_s, espera_base_s * (2 ** (intento - 1)))
            if espera > 0:
                dormir(espera * random.uniform(0.5, 1.0))
