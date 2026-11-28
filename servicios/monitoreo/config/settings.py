"""Configuración del servicio Monitoreo (rastreo). Lo común está en logistica_comun.settings_base."""

from pathlib import Path

from logistica_comun.settings_base import construir

globals().update(
    construir(
        servicio="monitoreo",
        base_dir=Path(__file__).resolve().parent.parent,
        apps=["monitoreo"],
        titulo="Monitoreo (rastreo)",
    )
)
