from django.contrib import admin

from .models import EventoRastreo, Rastreo


class EventoEnLinea(admin.TabularInline):
    model = EventoRastreo
    extra = 0
    readonly_fields = ("estado", "descripcion_publica", "ubicacion", "ocurrido_en", "recibido_en")
    fields = readonly_fields


@admin.register(Rastreo)
class RastreoAdmin(admin.ModelAdmin):
    list_display = ("guia", "estado_actual", "ultimo_evento_en", "actualizado_en")
    search_fields = ("guia",)
    inlines = [EventoEnLinea]
