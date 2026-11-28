import uuid

from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="Envio",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("guia", models.CharField(blank=True, max_length=32, null=True, unique=True)),
                ("cliente_id", models.CharField(db_index=True, max_length=64)),
                ("clave_idempotencia", models.CharField(max_length=100)),
                ("huella_solicitud", models.CharField(max_length=64)),
                (
                    "estado",
                    models.CharField(
                        choices=[
                            ("PENDIENTE_PAGO", "Pendiente Pago"),
                            ("CONFIRMADO", "Confirmado"),
                            ("CANCELADO", "Cancelado"),
                        ],
                        db_index=True,
                        default="PENDIENTE_PAGO",
                        max_length=20,
                    ),
                ),
                (
                    "motivo_cancelacion",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("PAGO_RECHAZADO", "Pago Rechazado"),
                            ("FALLA_SERVICIO", "Falla Servicio"),
                            ("CANCELADO_POR_CLIENTE", "Cancelado Por Cliente"),
                        ],
                        max_length=30,
                    ),
                ),
                ("detalle_cancelacion", models.CharField(blank=True, max_length=255)),
                (
                    "servicio",
                    models.CharField(choices=[("ESTANDAR", "Estandar"), ("EXPRESS", "Express")], max_length=20),
                ),
                (
                    "modalidad",
                    models.CharField(
                        choices=[
                            ("RECOLECCION_DOMICILIO", "Recoleccion Domicilio"),
                            ("ENTREGA_EN_SUCURSAL", "Entrega En Sucursal"),
                        ],
                        max_length=30,
                    ),
                ),
                ("remitente", models.JSONField(help_text="nombre, email, telefono")),
                (
                    "origen",
                    models.JSONField(
                        help_text="calle, numero, numero_interior, colonia, ciudad, estado, codigo_postal, referencias"
                    ),
                ),
                ("destinatario", models.JSONField()),
                ("destino", models.JSONField()),
                ("origen_estado", models.CharField(db_index=True, max_length=3)),
                ("destino_estado", models.CharField(max_length=3)),
                ("peso_kg", models.DecimalField(decimal_places=2, max_digits=6)),
                ("largo_cm", models.DecimalField(decimal_places=1, max_digits=6)),
                ("ancho_cm", models.DecimalField(decimal_places=1, max_digits=6)),
                ("alto_cm", models.DecimalField(decimal_places=1, max_digits=6)),
                ("descripcion_contenido", models.CharField(max_length=200)),
                ("valor_declarado", models.DecimalField(decimal_places=2, default=0, max_digits=12)),
                ("cotizacion", models.JSONField()),
                ("costo_total", models.DecimalField(decimal_places=2, max_digits=12)),
                ("transaccion_id", models.UUIDField(blank=True, null=True)),
                (
                    "reembolso_estado",
                    models.CharField(
                        choices=[
                            ("NO_APLICA", "No Aplica"),
                            ("PENDIENTE", "Pendiente"),
                            ("COMPLETADO", "Completado"),
                        ],
                        default="NO_APLICA",
                        max_length=20,
                    ),
                ),
                (
                    "requiere_conciliacion",
                    models.BooleanField(
                        default=False,
                        help_text="Una compensación falló y la debe terminar el comando conciliar_envios",
                    ),
                ),
                (
                    "region",
                    models.CharField(help_text="Región de origen: llave de fragmentación futura", max_length=20),
                ),
                ("creado_en", models.DateTimeField(auto_now_add=True)),
                ("actualizado_en", models.DateTimeField(auto_now=True)),
                ("confirmado_en", models.DateTimeField(blank=True, null=True)),
                ("cancelado_en", models.DateTimeField(blank=True, null=True)),
            ],
            options={
                "verbose_name": "envío",
                "ordering": ["-creado_en"],
                "indexes": [models.Index(fields=["estado", "actualizado_en"], name="envio_estado_actualizado_idx")],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("cliente_id", "clave_idempotencia"), name="envio_idempotencia_por_cliente"
                    )
                ],
            },
        ),
    ]
