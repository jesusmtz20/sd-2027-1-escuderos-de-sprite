"""Configuración del servicio Cobros. Lo común está en logistica_comun.settings_base."""

from pathlib import Path

from logistica_comun.settings_base import construir

globals().update(
    construir(
        servicio="cobros",
        base_dir=Path(__file__).resolve().parent.parent,
        apps=["cobros"],
        titulo="Cobros",
    )
)
