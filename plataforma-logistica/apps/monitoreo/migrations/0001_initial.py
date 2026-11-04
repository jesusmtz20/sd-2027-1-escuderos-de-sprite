import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="Rastreo",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("guia", models.CharField(max_length=32, unique=True)),
                ("estado_actual", models.CharField(max_length=30)),
                ("modalidad", models.CharField(max_length=30)),
                ("servicio", models.CharField(max_length=20)),
                ("origen_estado", models.CharField(max_length=3)),
                ("origen_ciudad", models.CharField(max_length=80)),
                ("destino_estado", models.CharField(max_length=3)),
                ("destino_ciudad", models.CharField(max_length=80)),
                ("region", models.CharField(blank=True, max_length=20)),
                ("ultimo_evento_en", models.DateTimeField()),
                ("entregado_en", models.DateTimeField(blank=True, null=True)),
                ("actualizado_en", models.DateTimeField(auto_now=True)),
            ],
        ),
        migrations.CreateModel(
            name="EventoRastreo",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                (
                    "evento_id",
                    models.UUIDField(
                        help_text="Mismo ID que en Gestión: evita aplicar un evento dos veces", unique=True
                    ),
                ),
                ("estado", models.CharField(max_length=30)),
                ("descripcion_publica", models.CharField(max_length=255)),
                ("ubicacion", models.CharField(blank=True, max_length=200)),
                ("ocurrido_en", models.DateTimeField(db_index=True)),
                ("recibido_en", models.DateTimeField(auto_now_add=True)),
                (
                    "rastreo",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="eventos",
                        to="monitoreo.rastreo",
                    ),
                ),
            ],
            options={"ordering": ["ocurrido_en"]},
        ),
    ]
