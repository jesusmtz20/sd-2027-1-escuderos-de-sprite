from django.db import migrations

from apps.cobros.semillas import RECARGOS, TARIFAS


def cargar(apps, schema_editor):
    alias = schema_editor.connection.alias
    Tarifa = apps.get_model("cobros", "Tarifa")
    Recargo = apps.get_model("cobros", "Recargo")
    for (servicio, zona), (base, kg_adicional, dias) in TARIFAS.items():
        Tarifa.objects.using(alias).update_or_create(
            servicio=servicio,
            zona=zona,
            defaults={"precio_base": base, "precio_kg_adicional": kg_adicional, "dias_habiles": dias},
        )
    for codigo, (descripcion, porcentaje, fijo, minimo) in RECARGOS.items():
        Recargo.objects.using(alias).update_or_create(
            codigo=codigo,
            defaults={"descripcion": descripcion, "porcentaje": porcentaje, "monto_fijo": fijo, "minimo": minimo},
        )


class Migration(migrations.Migration):
    dependencies = [("cobros", "0001_initial")]

    operations = [migrations.RunPython(cargar, migrations.RunPython.noop)]
