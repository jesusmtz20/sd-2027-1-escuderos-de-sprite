"""Notificaciones es dueño de los medios de contacto y del historial de avisos enviados."""

import uuid

from django.db import models


class ContactoEnvio(models.Model):
    """Medios de contacto por envío, para avisar de cada avance sin consultar a Registro."""

    class Rol(models.TextChoices):
        REMITENTE = "REMITENTE"
        DESTINATARIO = "DESTINATARIO"

    envio_id = models.UUIDField(db_index=True)
    guia = models.CharField(max_length=32, db_index=True)
    rol = models.CharField(max_length=20, choices=Rol.choices)
    cliente_id = models.CharField(max_length=64, blank=True, help_text="Cliente que generó el envío")
    nombre = models.CharField(max_length=120)
    email = models.EmailField(blank=True)
    telefono = models.CharField(max_length=20, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["envio_id", "rol"], name="contacto_unico_por_envio_rol")]

    def __str__(self):
        return f"{self.guia} {self.rol}"


class Notificacion(models.Model):
    class Canal(models.TextChoices):
        EMAIL = "EMAIL"
        SMS = "SMS"

    class Estado(models.TextChoices):
        ENVIADA = "ENVIADA"
        FALLIDA = "FALLIDA"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    clave_idempotencia = models.CharField(max_length=160, unique=True)
    tipo = models.CharField(max_length=40)
    envio_id = models.UUIDField(null=True, blank=True, db_index=True)
    guia = models.CharField(max_length=32, blank=True, db_index=True)
    cliente_id = models.CharField(max_length=64, blank=True, db_index=True)
    destinatario_rol = models.CharField(max_length=20)
    canal = models.CharField(max_length=10, choices=Canal.choices)
    destino = models.CharField(max_length=254)
    asunto = models.CharField(max_length=200)
    mensaje = models.TextField()
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.ENVIADA)
    creada_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-creada_en"]
        verbose_name_plural = "notificaciones"

    def __str__(self):
        return f"{self.tipo} → {self.destino}"
