import time

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import close_old_connections

from apps.gestion_detalles import outbox


class Command(BaseCommand):
    help = "Entrega a Monitoreo y Notificaciones los eventos pendientes del outbox."

    def add_arguments(self, parser):
        parser.add_argument("--continuo", action="store_true", help="Se queda corriendo (modo worker)")
        parser.add_argument("--intervalo", type=float, default=settings.OUTBOX["INTERVALO_S"])
        parser.add_argument("--lote", type=int, default=settings.OUTBOX["LOTE"])

    def handle(self, *args, continuo, intervalo, lote, **opciones):
        max_intentos = settings.OUTBOX["MAX_INTENTOS"]
        if not continuo:
            resultado = outbox.procesar_lote(limite=lote, max_intentos=max_intentos)
            self.stdout.write(f"Entregados: {resultado['procesados']} · con error: {resultado['fallidos']}")
            return

        self.stdout.write(self.style.SUCCESS(f"Procesador de outbox activo (cada {intervalo} s). Ctrl+C para salir."))
        try:
            while True:
                close_old_connections()
                try:
                    outbox.procesar_lote(limite=lote, max_intentos=max_intentos)
                except Exception as exc:  # noqa: BLE001 - p. ej. la base de gestión está caída
                    self.stderr.write(f"Error procesando el outbox: {exc}")
                time.sleep(intervalo)
        except KeyboardInterrupt:
            self.stdout.write("Procesador detenido.")
