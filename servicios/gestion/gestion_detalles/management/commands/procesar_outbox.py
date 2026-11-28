import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from gestion_detalles import outbox


class Command(BaseCommand):
    help = "Entrega a Monitoreo y Notificaciones los eventos pendientes del outbox."

    def add_arguments(self, parser):
        parser.add_argument("--continuo", action="store_true", help="Se queda corriendo (modo worker)")
        parser.add_argument("--intervalo", type=float, default=3.0, help="Segundos entre vueltas")
        parser.add_argument("--lote", type=int, default=20)

    def handle(self, *args, continuo, intervalo, lote, **opciones):
        if not continuo:
            resultado = outbox.procesar_lote(limite=lote)
            self.stdout.write(
                f"Entregados: {resultado['procesados']} · pendientes de reintento: {resultado['fallidos']}"
            )
            return

        self.stdout.write(self.style.SUCCESS(f"Procesador de outbox activo (cada {intervalo} s)."))
        while True:
            close_old_connections()
            try:
                outbox.procesar_lote(limite=lote)
            except Exception as exc:  # noqa: BLE001 - p. ej. la base de Gestión está caída: se reintenta
                self.stderr.write(f"Error procesando el outbox: {exc}")
            time.sleep(intervalo)
