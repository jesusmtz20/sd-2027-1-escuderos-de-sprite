"""
Registro es dueño de la información del envío y de los datos personales de
remitentes y destinatarios. Su `estado` es el estado COMERCIAL de la solicitud
(¿se pagó y se confirmó?); el avance físico del paquete lo lleva Gestión de
detalles y el cliente lo consulta en Monitoreo.
"""

import uuid

from django.db import models


class Envio(models.Model):
    class Estado(models.TextChoices):
        PENDIENTE_PAGO = "PENDIENTE_PAGO"
        CONFIRMADO = "CONFIRMADO"
        CANCELADO = "CANCELADO"

    class MotivoCancelacion(models.TextChoices):
        PAGO_RECHAZADO = "PAGO_RECHAZADO"
        FALLA_SERVICIO = "FALLA_SERVICIO"
        CANCELADO_POR_CLIENTE = "CANCELADO_POR_CLIENTE"

    class Servicio(models.TextChoices):
        ESTANDAR = "ESTANDAR"
        EXPRESS = "EXPRESS"

    class Modalidad(models.TextChoices):
        RECOLECCION_DOMICILIO = "RECOLECCION_DOMICILIO"
        ENTREGA_EN_SUCURSAL = "ENTREGA_EN_SUCURSAL"

    class EstadoReembolso(models.TextChoices):
        NO_APLICA = "NO_APLICA"
        PENDIENTE = "PENDIENTE"
        COMPLETADO = "COMPLETADO"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    guia = models.CharField(max_length=32, unique=True, null=True, blank=True)
    cliente_id = models.CharField(max_length=64, db_index=True)

    # Idempotencia: la misma Idempotency-Key del mismo cliente nunca crea dos envíos.
    clave_idempotencia = models.CharField(max_length=100)
    huella_solicitud = models.CharField(max_length=64)

    estado = models.CharField(max_length=20, choices=Estado.choices, default=Estado.PENDIENTE_PAGO, db_index=True)
    motivo_cancelacion = models.CharField(max_length=30, choices=MotivoCancelacion.choices, blank=True)
    detalle_cancelacion = models.CharField(max_length=255, blank=True)

    servicio = models.CharField(max_length=20, choices=Servicio.choices)
    modalidad = models.CharField(max_length=30, choices=Modalidad.choices)

    # Datos personales (solo este servicio los guarda completos)
    remitente = models.JSONField(help_text="nombre, email, telefono")
    origen = models.JSONField(
        help_text="calle, numero, numero_interior, colonia, ciudad, estado, codigo_postal, referencias"
    )
    destinatario = models.JSONField()
    destino = models.JSONField()
    origen_estado = models.CharField(max_length=3, db_index=True)
    destino_estado = models.CharField(max_length=3)

    # Paquete
    peso_kg = models.DecimalField(max_digits=6, decimal_places=2)
    largo_cm = models.DecimalField(max_digits=6, decimal_places=1)
    ancho_cm = models.DecimalField(max_digits=6, decimal_places=1)
    alto_cm = models.DecimalField(max_digits=6, decimal_places=1)
    descripcion_contenido = models.CharField(max_length=200)
    valor_declarado = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    # Cotización congelada al momento de crear el envío
    cotizacion = models.JSONField()
    costo_total = models.DecimalField(max_digits=12, decimal_places=2)

    transaccion_id = models.UUIDField(null=True, blank=True)
    reembolso_estado = models.CharField(
        max_length=20, choices=EstadoReembolso.choices, default=EstadoReembolso.NO_APLICA
    )
    requiere_conciliacion = models.BooleanField(
        default=False, help_text="Una compensación falló y la debe terminar el comando conciliar_envios"
    )
    region = models.CharField(max_length=20, help_text="Región de origen: llave de fragmentación futura")

    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)
    confirmado_en = models.DateTimeField(null=True, blank=True)
    cancelado_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-creado_en"]
        verbose_name = "envío"
        constraints = [
            models.UniqueConstraint(fields=["cliente_id", "clave_idempotencia"], name="envio_idempotencia_por_cliente")
        ]
        indexes = [models.Index(fields=["estado", "actualizado_en"], name="envio_estado_actualizado_idx")]

    def __str__(self):
        return f"{self.guia or self.id} · {self.estado}"


class AvisoPendiente(models.Model):
    """
    Aviso que no se pudo entregar a Notificaciones (estaba caído). Es un outbox
    pequeño: el comando conciliar_envios lo reenvía hasta que se entregue.
    """

    envio_id = models.UUIDField(db_index=True)
    tipo = models.CharField(max_length=40)
    payload = models.JSONField()
    intentos = models.PositiveIntegerField(default=0)
    ultimo_error = models.CharField(max_length=500, blank=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["creado_en"]
        verbose_name = "aviso pendiente"
        verbose_name_plural = "avisos pendientes"

    def __str__(self):
        return f"{self.tipo} · {self.envio_id}"
