import uuid

from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="Recargo",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("codigo", models.CharField(max_length=30, unique=True)),
                ("descripcion", models.CharField(max_length=200)),
                ("porcentaje", models.DecimalField(decimal_places=4, default=0, max_digits=6)),
                ("monto_fijo", models.DecimalField(decimal_places=2, default=0, max_digits=10)),
                ("minimo", models.DecimalField(decimal_places=2, default=0, max_digits=10)),
                ("activo", models.BooleanField(default=True)),
            ],
        ),
        migrations.CreateModel(
            name="Tarifa",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                (
                    "servicio",
                    models.CharField(choices=[("ESTANDAR", "ESTANDAR"), ("EXPRESS", "EXPRESS")], max_length=20),
                ),
                ("zona", models.PositiveSmallIntegerField()),
                (
                    "precio_base",
                    models.DecimalField(decimal_places=2, help_text="Incluye el primer kilo", max_digits=10),
                ),
                ("precio_kg_adicional", models.DecimalField(decimal_places=2, max_digits=10)),
                ("dias_habiles", models.PositiveSmallIntegerField()),
            ],
            options={
                "ordering": ["servicio", "zona"],
                "constraints": [
                    models.UniqueConstraint(fields=("servicio", "zona"), name="tarifa_unica_por_servicio_zona")
                ],
            },
        ),
        migrations.CreateModel(
            name="Transaccion",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("clave_idempotencia", models.CharField(max_length=120, unique=True)),
                ("referencia_envio", models.UUIDField(db_index=True)),
                ("cliente_id", models.CharField(db_index=True, max_length=64)),
                ("monto", models.DecimalField(decimal_places=2, max_digits=12)),
                ("moneda", models.CharField(default="MXN", max_length=3)),
                (
                    "estado",
                    models.CharField(
                        choices=[
                            ("PREAUTORIZADA", "Preautorizada"),
                            ("RECHAZADA", "Rechazada"),
                            ("CAPTURADA", "Capturada"),
                            ("ANULADA", "Anulada"),
                            ("REEMBOLSADA", "Reembolsada"),
                            ("ERROR", "Error"),
                        ],
                        max_length=20,
                    ),
                ),
                ("tarjeta_ultimos4", models.CharField(blank=True, max_length=4)),
                ("titular", models.CharField(blank=True, max_length=120)),
                ("codigo_autorizacion", models.CharField(blank=True, max_length=30)),
                ("codigo_rechazo", models.CharField(blank=True, max_length=40)),
                ("motivo_rechazo", models.CharField(blank=True, max_length=255)),
                ("creada_en", models.DateTimeField(auto_now_add=True)),
                ("actualizada_en", models.DateTimeField(auto_now=True)),
                ("capturada_en", models.DateTimeField(blank=True, null=True)),
                ("anulada_en", models.DateTimeField(blank=True, null=True)),
                ("reembolsada_en", models.DateTimeField(blank=True, null=True)),
            ],
            options={"ordering": ["-creada_en"]},
        ),
    ]
