from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import connection

# Número arbitrario y fijo: identifica el candado de migraciones en PostgreSQL.
LLAVE_CANDADO = 7_431_2026


class Command(BaseCommand):
    help = (
        "Aplica las migraciones con un candado de PostgreSQL (pg_advisory_lock). "
        "Cuando arrancan varias réplicas del mismo servicio a la vez, solo una migra; "
        "las demás esperan y luego ven que no hay nada pendiente."
    )

    def handle(self, *args, **opciones):
        if connection.vendor != "postgresql":
            call_command("migrate", interactive=False, verbosity=opciones["verbosity"])
            return
        with connection.cursor() as cursor:
            # Migrar puede tardar más que los timeouts normales de las consultas.
            cursor.execute("SET statement_timeout = 0")
            cursor.execute("SET lock_timeout = 0")
            cursor.execute("SELECT pg_advisory_lock(%s)", [LLAVE_CANDADO])
            try:
                call_command("migrate", interactive=False, verbosity=opciones["verbosity"])
            finally:
                cursor.execute("SELECT pg_advisory_unlock(%s)", [LLAVE_CANDADO])
