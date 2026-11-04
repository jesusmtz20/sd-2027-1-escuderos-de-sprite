import time

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import close_old_connections

from apps.registro import services


class Command(BaseCommand):
    help = "Termina envíos que quedaron a medias (proceso interrumpido o compensación fallida)."

    def add_arguments(self, parser):
        parser.add_argument("--minutos", type=int, default=settings.CONCILIACION_MINUTOS)
        parser.add_argument("--continuo", action="store_true", help="Se queda corriendo")
        parser.add_argument("--intervalo", type=float, default=60.0)

    def handle(self, *args, minutos, continuo, intervalo, **opciones):
        while True:
            close_old_connections()
            try:
                resultado = services.conciliar(minutos=minutos)
                if any(resultado.values()) or not continuo:
                    self.stdout.write(f"Conciliación: {resultado}")
            except Exception as exc:  # noqa: BLE001
                self.stderr.write(f"Error en la conciliación: {exc}")
            if not continuo:
                return
            time.sleep(intervalo)
