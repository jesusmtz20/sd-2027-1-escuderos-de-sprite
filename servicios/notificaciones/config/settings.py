"""Configuración del servicio Notificaciones. Lo común está en logistica_comun.settings_base."""

from pathlib import Path

from logistica_comun.settings_base import construir

globals().update(
    construir(
        servicio="notificaciones",
        base_dir=Path(__file__).resolve().parent.parent,
        apps=["notificaciones"],
        titulo="Notificaciones",
    )
)
