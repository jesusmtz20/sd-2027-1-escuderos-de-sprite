import uuid

import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models

ESTADOS = [
    ("CONFIRMADO", "CONFIRMADO"),
    ("RECOLECCION_ASIGNADA", "RECOLECCION_ASIGNADA"),
    ("RECOLECTADO", "RECOLECTADO"),
    ("RECIBIDO_EN_SUCURSAL", "RECIBIDO_EN_SUCURSAL"),
    ("EN_TRANSITO", "EN_TRANSITO"),
    ("EN_SUCURSAL_DESTINO", "EN_SUCURSAL_DESTINO"),
    ("EN_REPARTO", "EN_REPARTO"),
    ("ENTREGADO", "ENTREGADO"),
    ("INCIDENCIA", "INCIDENCIA"),
    ("CANCELADO", "CANCELADO"),
]

MODALIDADES = [
    ("RECOLECCION_DOMICILIO", "RECOLECCION_DOMICILIO"),
    ("ENTREGA_EN_SUCURSAL", "ENTREGA_EN_SUCURSAL"),
]


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="Sucursal",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("codigo", models.CharField(max_length=12, unique=True)),
                ("nombre", models.CharField(max_length=120)),
                ("estado", models.CharField(db_index=True, help_text="Código ISO del estado", max_length=3)),
                ("ciudad", models.CharField(max_length=80)),
                ("activa", models.BooleanField(default=True)),
            ],
            options={"ordering": ["codigo"], "verbose_name_plural": "sucursales"},
        ),
        migrations.CreateModel(
            name="Empleado",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                (
                    "identificador",
                    models.CharField(help_text="Valor que llega en X-User-Id", max_length=64, unique=True),
                ),
                ("nombre", models.CharField(max_length=120)),
                (
                    "rol",
                    models.CharField(
                        choices=[("OPERADOR_SUCURSAL", "Operador Sucursal"), ("REPARTIDOR", "Repartidor")],
                        max_length=20,
                    ),
                ),
                ("activo", models.BooleanField(default=True)),
                (
                    "sucursal",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="empleados",
                        to="gestion_detalles.sucursal",
                    ),
                ),
            ],
            options={"ordering": ["identificador"]},
        ),
        migrations.CreateModel(
            name="EnvioOperativo",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("guia", models.CharField(max_length=32, unique=True)),
                ("envio_id", models.UUIDField(help_text="ID del envío en el módulo Registro", unique=True)),
                ("modalidad", models.CharField(choices=MODALIDADES, max_length=30)),
                ("servicio", models.CharField(max_length=20)),
                ("origen_estado", models.CharField(max_length=3)),
                ("origen_ciudad", models.CharField(max_length=80)),
                ("destino_estado", models.CharField(max_length=3)),
                ("destino_ciudad", models.CharField(max_length=80)),
                ("peso_facturable_kg", models.DecimalField(decimal_places=1, max_digits=6)),
                (
                    "estado",
                    models.CharField(choices=ESTADOS, db_index=True, default="CONFIRMADO", max_length=30),
                ),
                ("estado_antes_incidencia", models.CharField(blank=True, max_length=30)),
                (
                    "region",
                    models.CharField(help_text="Región de origen: llave de fragmentación futura", max_length=20),
                ),
                ("creado_en", models.DateTimeField(auto_now_add=True)),
                ("actualizado_en", models.DateTimeField(auto_now=True)),
                (
                    "repartidor",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="envios_asignados",
                        to="gestion_detalles.empleado",
                    ),
                ),
                (
                    "sucursal_destino",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="envios_entrantes",
                        to="gestion_detalles.sucursal",
                    ),
                ),
                (
                    "sucursal_origen",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="envios_salientes",
                        to="gestion_detalles.sucursal",
                    ),
                ),
            ],
            options={
                "verbose_name": "envío operativo",
                "verbose_name_plural": "envíos operativos",
                "ordering": ["-creado_en"],
            },
        ),
        migrations.CreateModel(
            name="EventoEnvio",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("estado_anterior", models.CharField(blank=True, max_length=30)),
                ("estado", models.CharField(max_length=30)),
                ("actor_rol", models.CharField(max_length=20)),
                ("actor_id", models.CharField(max_length=64)),
                ("tipo_incidencia", models.CharField(blank=True, max_length=30)),
                ("recibido_por", models.CharField(blank=True, max_length=120)),
                ("descripcion", models.TextField(blank=True)),
                ("ocurrido_en", models.DateTimeField(db_index=True, default=django.utils.timezone.now)),
                (
                    "envio",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="eventos",
                        to="gestion_detalles.enviooperativo",
                    ),
                ),
                (
                    "repartidor",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="gestion_detalles.empleado",
                    ),
                ),
                (
                    "sucursal",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="gestion_detalles.sucursal",
                    ),
                ),
            ],
            options={"ordering": ["ocurrido_en"]},
        ),
        migrations.CreateModel(
            name="MensajeOutbox",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("evento_id", models.UUIDField(unique=True)),
                ("tipo", models.CharField(max_length=40)),
                ("payload", models.JSONField()),
                ("creado_en", models.DateTimeField(auto_now_add=True)),
                (
                    "entregado_a",
                    models.JSONField(blank=True, default=list, help_text="Destinos que ya confirmaron la entrega"),
                ),
                ("proximo_intento_en", models.DateTimeField(default=django.utils.timezone.now)),
                (
                    "procesado_en",
                    models.DateTimeField(blank=True, help_text="Cuando TODOS los destinos lo recibieron", null=True),
                ),
                ("intentos", models.PositiveIntegerField(default=0)),
                ("ultimo_error", models.TextField(blank=True)),
            ],
            options={
                "ordering": ["creado_en"],
                "indexes": [models.Index(fields=["procesado_en", "proximo_intento_en"], name="outbox_pendientes_idx")],
            },
        ),
    ]
