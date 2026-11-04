"""Huella de una solicitud para detectar reutilización de una Idempotency-Key con otro cuerpo."""

import hashlib
import json


def huella(datos) -> str:
    texto = json.dumps(datos, sort_keys=True, default=str, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()
