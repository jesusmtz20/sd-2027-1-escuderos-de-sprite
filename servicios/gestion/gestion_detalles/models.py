"""
Gestión de detalles es dueño de los roles, las acciones de los empleados y los
eventos del trayecto. Es la FUENTE DE VERDAD del estado operativo del paquete;
Monitoreo solo guarda una copia de lectura que se actualiza por eventos.
"""

import uuid

from django.db import models
from django.utils import timezone

from .maquina_estados import Estado, Modalidad


class Sucursal(models.Model):
    codigo = models.CharField(max_length=12, unique=True)
    nombre = models.CharField(max_length=120)
    estado = models.CharField(max_length=3, db_index=True, help_text="Código ISO del estado")
    ciudad = models.CharField(max_length=80)
    activa = models.BooleanField(default=True)

    class Meta:
        ordering = ["codigo"]
        verbose_name_plural = "sucursales"

    def __str__(self):
        return f"{self.codigo} · {self.nombre}"


class Empleado(models.Model):
    class Rol(models.TextChoices):
        OPERADOR_SUCURSAL = "OPERADOR_SUCURSAL"
        REPARTIDOR = "REPARTIDOR"

    identificador = models.CharField(max_length=64, unique=True, help_text="Valor que llega en X-User-Id")
    nombre = models.CharField(max_length=120)
    rol = models.CharField(max_length=20, choices=Rol.choices)
    sucursal = models.ForeignKey(Sucursal, on_delete=models.PROTECT, related_name="empleados")
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["identificador"]

    def __str__(self):
        return f"{self.identificador} ({self.rol})"


class EnvioOperativo(models.Model):
    ESTADOS = [(e, e) for e in Estado.TODOS]
    MODALIDADES = [(m, m) for m in Modalidad.TODAS]

    guia = models.CharField(max_length=32, unique=True)
    envio_id = models.UUIDField(unique=True, help_text="ID del envío en el módulo Registro")
    modalidad = models.CharField(max_length=30, choices=MODALIDADES)
    servicio = models.CharField(max_length=20)
    origen_estado = models.CharField(max_length=3)
    origen_ciudad = models.CharField(max_length=80)
    destino_estado = models.CharField(max_length=3)
    destino_ciudad = models.CharField(max_length=80)
    peso_facturable_kg = models.DecimalField(max_digits=6, decimal_places=1)
    sucursal_origen = models.ForeignKey(Sucursal, on_delete=models.PROTECT, related_name="envios_salientes")
    sucursal_destino = models.ForeignKey(Sucursal, on_delete=models.PROTECT, related_name="envios_entrantes")
    estado = models.CharField(max_length=30, choices=ESTADOS, default=Estado.CONFIRMADO, db_index=True)
    estado_antes_incidencia = models.CharField(max_length=30, blank=True)
    repartidor = models.ForeignKey(
        Empleado, on_delete=models.SET_NULL, null=True, blank=True, related_name="envios_asignados"
    )
    region = models.CharField(max_length=20, help_text="Región de origen: llave de fragmentación futura")
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-creado_en"]
        verbose_name = "envío operativo"
        verbose_name_plural = "envíos operativos"

    @property
    def mismo_hub(self) -> bool:
        return self.sucursal_origen_id == self.sucursal_destino_id

    def __str__(self):
        return f"{self.guia} · {self.estado}"


class EventoEnvio(models.Model):
    """Bitácora inmutable de todo lo que le pasa al paquete (quién, qué, cuándo, dónde)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    envio = models.ForeignKey(EnvioOperativo, on_delete=models.CASCADE, related_name="eventos")
    estado_anterior = models.CharField(max_length=30, blank=True)
    estado = models.CharField(max_length=30)
    actor_rol = models.CharField(max_length=20)
    actor_id = models.CharField(max_length=64)
    sucursal = models.ForeignKey(Sucursal, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    repartidor = models.ForeignKey(Empleado, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    tipo_incidencia = models.CharField(max_length=30, blank=True)
    recibido_por = models.CharField(max_length=120, blank=True)
    descripcion = models.TextField(blank=True)
    ocurrido_en = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["ocurrido_en"]

    def __str__(self):
        return f"{self.envio.guia}: {self.estado_anterior or '∅'} → {self.estado}"


class MensajeOutbox(models.Model):
    """
    Patrón Transactional Outbox: el evento se guarda en la MISMA transacción que
    el cambio de estado, así nunca hay un cambio sin evento ni un evento sin
    cambio. Un proceso aparte (`procesar_outbox`) lo entrega por HTTP a cada
    destino (Monitoreo y Notificaciones). Si un destino está caído, el mensaje
    espera y se reintenta con espera creciente: consistencia eventual sin
    perder eventos.
    """

    DESTINOS = ("monitoreo", "notificaciones")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    evento_id = models.UUIDField(unique=True)
    tipo = models.CharField(max_length=40)
    payload = models.JSONField()
    creado_en = models.DateTimeField(auto_now_add=True)
    entregado_a = models.JSONField(default=list, blank=True, help_text="Destinos que ya confirmaron la entrega")
    proximo_intento_en = models.DateTimeField(default=timezone.now)
    procesado_en = models.DateTimeField(null=True, blank=True, help_text="Cuando TODOS los destinos lo recibieron")
    intentos = models.PositiveIntegerField(default=0)
    ultimo_error = models.TextField(blank=True)

    class Meta:
        ordering = ["creado_en"]
        indexes = [models.Index(fields=["procesado_en", "proximo_intento_en"], name="outbox_pendientes_idx")]

    @property
    def destinos_pendientes(self) -> list[str]:
        return [d for d in self.DESTINOS if d not in self.entregado_a]

    def __str__(self):
        return f"{self.tipo} {self.evento_id} ({'procesado' if self.procesado_en else 'pendiente'})"
