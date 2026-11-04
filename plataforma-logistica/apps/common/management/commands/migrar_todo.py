from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Aplica las migraciones en todas las bases (default + una por módulo)."

    def handle(self, *args, **opciones):
        for alias in settings.DATABASES:
            self.stdout.write(self.style.MIGRATE_HEADING(f"→ Migrando base '{alias}'"))
            call_command("migrate", database=alias, interactive=False, verbosity=opciones["verbosity"])
        self.stdout.write(self.style.SUCCESS("Todas las bases están al día."))
