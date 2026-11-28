"""Configuración del servicio Gestión de detalles. Lo común está en logistica_comun.settings_base."""

from pathlib import Path

from logistica_comun.settings_base import construir

globals().update(
    construir(
        servicio="gestion",
        base_dir=Path(__file__).resolve().parent.parent,
        apps=["gestion_detalles"],
        titulo="Gestión de detalles",
    )
)
