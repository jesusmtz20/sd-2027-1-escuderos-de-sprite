import json

from django.core.management.base import BaseCommand

from gestion_detalles import outbox


class Command(BaseCommand):
    help = "Muestra cuántos eventos del outbox faltan por entregar a cada destino."

    def handle(self, *args, **opciones):
        self.stdout.write(json.dumps(outbox.resumen()))
