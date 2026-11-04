"""
Números de guía (lógica pura, sin Django).

Formato: MX-<ORIGEN>-<DESTINO>-<AÑO>-<8 caracteres>
Ejemplo: MX-CMX-YUC-2026-7K3QF9XA

ORIGEN y DESTINO son códigos ISO 3166-2:MX de 3 letras. Los 8 caracteres usan
el alfabeto Crockford base32 (sin I, L, O ni U para evitar confusiones al
dictarlos) y se generan con `secrets`: hay 32^8 ≈ 1.1 billones de combinaciones
por ruta y año.
"""

import re
import secrets

ALFABETO = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
LONGITUD_SUFIJO = 8
PATRON = re.compile(r"^MX-[A-Z]{3}-[A-Z]{3}-\d{4}-[0-9A-HJKMNP-TV-Z]{8}$")


def generar_guia(origen: str, destino: str, anio: int) -> str:
    sufijo = "".join(secrets.choice(ALFABETO) for _ in range(LONGITUD_SUFIJO))
    return f"MX-{origen}-{destino}-{anio}-{sufijo}"


def es_guia_valida(guia: str) -> bool:
    return bool(PATRON.match(guia or ""))
