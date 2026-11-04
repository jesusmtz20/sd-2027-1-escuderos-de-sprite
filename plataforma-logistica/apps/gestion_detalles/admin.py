from django.contrib import admin

from .models import Empleado, EnvioOperativo, EventoEnvio, MensajeOutbox, Sucursal


@admin.register(Sucursal)
class SucursalAdmin(admin.ModelAdmin):
    list_display = ("codigo", "nombre", "estado", "ciudad", "activa")
    list_filter = ("activa",)


@admin.register(Empleado)
class EmpleadoAdmin(admin.ModelAdmin):
    list_display = ("identificador", "nombre", "rol", "sucursal", "activo")
    list_filter = ("rol", "activo")


class EventoEnLinea(admin.TabularInline):
    model = EventoEnvio
    extra = 0
    can_delete = False
    readonly_fields = ("estado_anterior", "estado", "actor_rol", "actor_id", "sucursal", "descripcion", "ocurrido_en")
    fields = readonly_fields


@admin.register(EnvioOperativo)
class EnvioOperativoAdmin(admin.ModelAdmin):
    list_display = ("guia", "estado", "modalidad", "sucursal_origen", "sucursal_destino", "repartidor")
    list_filter = ("estado", "modalidad")
    search_fields = ("guia",)
    inlines = [EventoEnLinea]


@admin.register(MensajeOutbox)
class MensajeOutboxAdmin(admin.ModelAdmin):
    list_display = ("evento_id", "tipo", "creado_en", "procesado_en", "intentos")
    list_filter = ("procesado_en",)
