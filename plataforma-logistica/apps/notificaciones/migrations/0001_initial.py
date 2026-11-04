import uuid

from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="ContactoEnvio",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("envio_id", models.UUIDField(db_index=True)),
                ("guia", models.CharField(db_index=True, max_length=32)),
                (
                    "rol",
                    models.CharField(
                        choices=[("REMITENTE", "Remitente"), ("DESTINATARIO", "Destinatario")], max_length=20
                    ),
                ),
                (
                    "cliente_id",
                    models.CharField(blank=True, help_text="Cliente que generó el envío", max_length=64),
                ),
                ("nombre", models.CharField(max_length=120)),
                ("email", models.EmailField(blank=True, max_length=254)),
                ("telefono", models.CharField(blank=True, max_length=20)),
            ],
            options={
                "constraints": [
                    models.UniqueConstraint(fields=("envio_id", "rol"), name="contacto_unico_por_envio_rol")
                ],
            },
        ),
        migrations.CreateModel(
            name="Notificacion",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("clave_idempotencia", models.CharField(max_length=160, unique=True)),
                ("tipo", models.CharField(max_length=40)),
                ("envio_id", models.UUIDField(blank=True, db_index=True, null=True)),
                ("guia", models.CharField(blank=True, db_index=True, max_length=32)),
                ("cliente_id", models.CharField(blank=True, db_index=True, max_length=64)),
                ("destinatario_rol", models.CharField(max_length=20)),
                ("canal", models.CharField(choices=[("EMAIL", "Email"), ("SMS", "Sms")], max_length=10)),
                ("destino", models.CharField(max_length=254)),
                ("asunto", models.CharField(max_length=200)),
                ("mensaje", models.TextField()),
                (
                    "estado",
                    models.CharField(
                        choices=[("ENVIADA", "Enviada"), ("FALLIDA", "Fallida")], default="ENVIADA", max_length=10
                    ),
                ),
                ("creada_en", models.DateTimeField(auto_now_add=True)),
            ],
            options={"ordering": ["-creada_en"], "verbose_name_plural": "notificaciones"},
        ),
    ]
