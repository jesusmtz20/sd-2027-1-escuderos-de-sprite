from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("registro", "0001_initial")]

    operations = [
        migrations.CreateModel(
            name="AvisoPendiente",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("envio_id", models.UUIDField(db_index=True)),
                ("tipo", models.CharField(max_length=40)),
                ("payload", models.JSONField()),
                ("intentos", models.PositiveIntegerField(default=0)),
                ("ultimo_error", models.CharField(blank=True, max_length=500)),
                ("creado_en", models.DateTimeField(auto_now_add=True)),
            ],
            options={
                "verbose_name": "aviso pendiente",
                "verbose_name_plural": "avisos pendientes",
                "ordering": ["creado_en"],
            },
        ),
    ]
