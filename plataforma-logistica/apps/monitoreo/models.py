"""
Monitoreo es dueño del rastreo y de lo que se muestra al usuario. Es una vista
de LECTURA construida a partir de los eventos de Gestión de detalles
(consistencia eventual): puede ir unos segundos atrás de la fuente de verdad.
"""

from django.db import models


class Rastreo(models.Model):
    guia = models.CharField(max_length=32, unique=True)
    estado_actual = models.CharField(max_length=30)
    modalidad = models.CharField(max_length=30)
    servicio = models.CharField(max_length=20)
    origen_estado = models.CharField(max_length=3)
    origen_ciudad = models.CharField(max_length=80)
    destino_estado = models.CharField(max_length=3)
    destino_ciudad = models.CharField(max_length=80)
    region = models.CharField(max_length=20, blank=True)
    ultimo_evento_en = models.DateTimeField()
    entregado_en = models.DateTimeField(null=True, blank=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.guia} · {self.estado_actual}"


class EventoRastreo(models.Model):
    evento_id = models.UUIDField(unique=True, help_text="Mismo ID que en Gestión: evita aplicar un evento dos veces")
    rastreo = models.ForeignKey(Rastreo, on_delete=models.CASCADE, related_name="eventos")
    estado = models.CharField(max_length=30)
    descripcion_publica = models.CharField(max_length=255)
    ubicacion = models.CharField(max_length=200, blank=True)
    ocurrido_en = models.DateTimeField(db_index=True)
    recibido_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["ocurrido_en"]

    def __str__(self):
        return f"{self.rastreo.guia}: {self.estado}"
