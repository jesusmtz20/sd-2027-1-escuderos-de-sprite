from django.contrib import admin

from .models import Envio


@admin.register(Envio)
class EnvioAdmin(admin.ModelAdmin):
    list_display = (
        "guia",
        "estado",
        "motivo_cancelacion",
        "cliente_id",
        "servicio",
        "modalidad",
        "costo_total",
        "creado_en",
    )
    list_filter = ("estado", "motivo_cancelacion", "servicio", "modalidad", "requiere_conciliacion")
    search_fields = ("guia", "id", "cliente_id")
