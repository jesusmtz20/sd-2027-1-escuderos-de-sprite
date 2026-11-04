from django.contrib import admin

from .models import Recargo, Tarifa, Transaccion


@admin.register(Tarifa)
class TarifaAdmin(admin.ModelAdmin):
    list_display = ("servicio", "zona", "precio_base", "precio_kg_adicional", "dias_habiles")


@admin.register(Recargo)
class RecargoAdmin(admin.ModelAdmin):
    list_display = ("codigo", "porcentaje", "monto_fijo", "minimo", "activo")


@admin.register(Transaccion)
class TransaccionAdmin(admin.ModelAdmin):
    list_display = ("id", "estado", "monto", "cliente_id", "referencia_envio", "creada_en")
    list_filter = ("estado",)
    search_fields = ("id", "cliente_id", "referencia_envio")
    readonly_fields = [f.name for f in Transaccion._meta.fields]  # el dinero no se edita a mano
