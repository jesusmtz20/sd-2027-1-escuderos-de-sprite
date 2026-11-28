"""Configuración del servicio Registro de envíos. Lo común está en logistica_comun.settings_base."""

import os
from pathlib import Path

from logistica_comun.settings_base import construir

globals().update(
    construir(
        servicio="registro",
        base_dir=Path(__file__).resolve().parent.parent,
        apps=["registro"],
        titulo="Registro de envíos",
    )
)

# Minutos tras los cuales un envío que quedó a medias (PENDIENTE_PAGO) se concilia.
CONCILIACION_MINUTOS = int(os.environ.get("CONCILIACION_MINUTOS", 10))
