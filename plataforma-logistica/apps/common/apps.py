from django.apps import AppConfig


class CommonConfig(AppConfig):
    """Utilidades compartidas. No tiene modelos ni depende de ningún módulo de dominio."""

    name = "apps.common"
    label = "common"
    verbose_name = "Utilidades comunes"

    def ready(self):
        # Registra cómo se documentan los encabezados de identidad en Swagger.
        from . import esquema  # noqa: F401
