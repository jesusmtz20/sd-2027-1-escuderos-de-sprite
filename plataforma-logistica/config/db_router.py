"""Enruta cada módulo de dominio a su propia base de datos."""

from django.conf import settings


class RouterPorModulo:
    """
    - Los modelos de `apps.<modulo>` leen, escriben y migran SOLO en la base `<modulo>`.
    - Todo lo demás (admin, auth, sesiones, contenttypes) vive en `default`.
    - No se permiten relaciones (ForeignKey) entre bases: los módulos se referencian
      por identificadores (guía, UUID), igual que lo harán los microservicios.
    """

    @staticmethod
    def _alias(app_label: str) -> str:
        return app_label if app_label in settings.MODULOS_CON_BASE else "default"

    def db_for_read(self, model, **hints):
        return self._alias(model._meta.app_label)

    def db_for_write(self, model, **hints):
        return self._alias(model._meta.app_label)

    def allow_relation(self, obj1, obj2, **hints):
        return self._alias(obj1._meta.app_label) == self._alias(obj2._meta.app_label)

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        return db == self._alias(app_label)
