"""Cobros es dueño de la información financiera y de los costos del negocio."""

import uuid

from django.db import models

from .tarifas import Servicio


class Tarifa(models.Model):
    servicio = models.CharField(max_length=20, choices=[(s, s) for s in Servicio.TODOS])
    zona = models.PositiveSmallIntegerField()
    precio_base = models.DecimalField(max_digits=10, decimal_places=2, help_text="Incluye el primer kilo")
    precio_kg_adicional = models.DecimalField(max_digits=10, decimal_places=2)
    dias_habiles = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ["servicio", "zona"]
        constraints = [models.UniqueConstraint(fields=["servicio", "zona"], name="tarifa_unica_por_servicio_zona")]

    def __str__(self):
        return f"{self.servicio} zona {self.zona}"


class Recargo(models.Model):
    codigo = models.CharField(max_length=30, unique=True)
    descripcion = models.CharField(max_length=200)
    porcentaje = models.DecimalField(max_digits=6, decimal_places=4, default=0)
    monto_fijo = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    minimo = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    activo = models.BooleanField(default=True)

    def __str__(self):
        return self.codigo


class Transaccion(models.Model):
    """
    Ciclo de vida de un cobro con preautorización (retención de fondos):

        PREAUTORIZADA ──capturar──▶ CAPTURADA ──reembolsar──▶ REEMBOLSADA
              │
              └──anular──▶ ANULADA

    RECHAZADA: la pasarela negó la preautorización.
    ERROR: la pasarela no respondió; se puede reintentar con la misma clave.
    """

    class Estado(models.TextChoices):
        PREAUTORIZADA = "PREAUTORIZADA"
        RECHAZADA = "RECHAZADA"
        CAPTURADA = "CAPTURADA"
        ANULADA = "ANULADA"
        REEMBOLSADA = "REEMBOLSADA"
        ERROR = "ERROR"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    clave_idempotencia = models.CharField(max_length=120, unique=True)
    referencia_envio = models.UUIDField(db_index=True)
    cliente_id = models.CharField(max_length=64, db_index=True)
    monto = models.DecimalField(max_digits=12, decimal_places=2)
    moneda = models.CharField(max_length=3, default="MXN")
    estado = models.CharField(max_length=20, choices=Estado.choices)
    tarjeta_ultimos4 = models.CharField(max_length=4, blank=True)
    titular = models.CharField(max_length=120, blank=True)
    codigo_autorizacion = models.CharField(max_length=30, blank=True)
    codigo_rechazo = models.CharField(max_length=40, blank=True)
    motivo_rechazo = models.CharField(max_length=255, blank=True)
    creada_en = models.DateTimeField(auto_now_add=True)
    actualizada_en = models.DateTimeField(auto_now=True)
    capturada_en = models.DateTimeField(null=True, blank=True)
    anulada_en = models.DateTimeField(null=True, blank=True)
    reembolsada_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-creada_en"]

    def __str__(self):
        return f"{self.id} {self.estado} {self.monto} {self.moneda}"
