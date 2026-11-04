from django.contrib import admin

from .models import ContactoEnvio, Notificacion


@admin.register(Notificacion)
class NotificacionAdmin(admin.ModelAdmin):
    list_display = ("tipo", "guia", "destinatario_rol", "canal", "destino", "estado", "creada_en")
    list_filter = ("tipo", "canal", "estado")
    search_fields = ("guia", "destino")


@admin.register(ContactoEnvio)
class ContactoEnvioAdmin(admin.ModelAdmin):
    list_display = ("guia", "rol", "nombre", "email", "telefono")
    search_fields = ("guia",)
