from django.db import migrations

from apps.common.geografia import ESTADOS
from apps.gestion_detalles.semillas import CIUDADES_SEDE, EMPLEADOS_DEMO, codigo_sucursal


def cargar(apps, schema_editor):
    alias = schema_editor.connection.alias
    Sucursal = apps.get_model("gestion_detalles", "Sucursal")
    Empleado = apps.get_model("gestion_detalles", "Empleado")

    for estado in ESTADOS:
        ciudad = CIUDADES_SEDE[estado]
        Sucursal.objects.using(alias).update_or_create(
            codigo=codigo_sucursal(estado),
            defaults={"nombre": f"Sucursal {ciudad}", "estado": estado, "ciudad": ciudad},
        )

    for identificador, (nombre, rol, estado) in EMPLEADOS_DEMO.items():
        sucursal = Sucursal.objects.using(alias).get(codigo=codigo_sucursal(estado))
        Empleado.objects.using(alias).update_or_create(
            identificador=identificador,
            defaults={"nombre": nombre, "rol": rol, "sucursal": sucursal},
        )


class Migration(migrations.Migration):
    dependencies = [("gestion_detalles", "0001_initial")]

    operations = [migrations.RunPython(cargar, migrations.RunPython.noop)]
