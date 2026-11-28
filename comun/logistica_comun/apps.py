from django.apps import AppConfig


class LogisticaComunConfig(AppConfig):
    """Utilidades compartidas. No tiene modelos ni conoce a ningún servicio."""

    name = "logistica_comun"
    label = "comun"
    verbose_name = "Utilidades comunes"

    def ready(self):
        from . import esquema  # noqa: F401  registra la documentación de los encabezados
