"""
Asociación de eventos → notificaciones (lógica pura, sin Django).

Notificaciones es dueño de esta asociación: decide a quién se avisa de cada
evento y con qué mensaje. El canal se elige por contacto: correo si hay email,
SMS si solo hay teléfono.
"""

from dataclasses import dataclass

REMITENTE = "REMITENTE"
DESTINATARIO = "DESTINATARIO"


@dataclass(frozen=True)
class Plantilla:
    asunto: str
    mensaje: str


class _Seguro(dict):
    def __missing__(self, clave):
        return ""


# Avisos que envía Registro con el resultado del alta o la cancelación.
DIRECTAS: dict[str, dict[str, Plantilla]] = {
    "ENVIO_CONFIRMADO": {
        REMITENTE: Plantilla(
            "Tu envío {guia} está confirmado",
            "Hola {remitente_nombre}: recibimos tu pago de ${total} MXN. Tu número de guía es {guia}. "
            "{instruccion} Puedes rastrearlo en cualquier momento con tu guía.",
        ),
        DESTINATARIO: Plantilla(
            "Tienes un paquete en camino",
            "Hola {destinatario_nombre}: {remitente_nombre} te envió un paquete. Guía de rastreo: {guia}.",
        ),
    },
    "PAGO_RECHAZADO": {
        REMITENTE: Plantilla(
            "No pudimos procesar tu pago",
            "Hola {remitente_nombre}: tu pago fue rechazado. Motivo: {motivo} "
            "No se generó número de guía ni se realizó ningún cargo. Puedes intentar con otra tarjeta.",
        ),
    },
    "ENVIO_CANCELADO_FALLA": {
        REMITENTE: Plantilla(
            "No pudimos completar tu envío",
            "Hola {remitente_nombre}: {motivo} Puedes intentarlo de nuevo en unos minutos.",
        ),
    },
    "ENVIO_CANCELADO_CLIENTE": {
        REMITENTE: Plantilla(
            "Cancelaste tu envío {guia}",
            "Hola {remitente_nombre}: tu envío {guia} fue cancelado. {detalle_reembolso}",
        ),
        DESTINATARIO: Plantilla(
            "Un envío para ti fue cancelado",
            "Hola {destinatario_nombre}: el envío {guia} que te mandó {remitente_nombre} fue cancelado.",
        ),
    },
}

# Avisos por cada avance operativo que publica Gestión de detalles.
OPERATIVAS: dict[str, dict[str, Plantilla]] = {
    "RECOLECCION_ASIGNADA": {
        REMITENTE: Plantilla(
            "Programamos tu recolección", "Un repartidor pasará por el paquete {guia} a tu domicilio."
        ),
    },
    "RECOLECTADO": {
        REMITENTE: Plantilla("Recolectamos tu paquete", "Ya tenemos tu paquete {guia}. Lo llevamos a la sucursal."),
    },
    "RECIBIDO_EN_SUCURSAL": {
        REMITENTE: Plantilla("Tu paquete está en sucursal", "Recibimos el paquete {guia} en {ubicacion}."),
    },
    "EN_TRANSITO": {
        REMITENTE: Plantilla("Tu paquete va en camino", "El paquete {guia} salió rumbo a {destino}."),
        DESTINATARIO: Plantilla("Tu paquete va en camino", "El paquete {guia} salió rumbo a {destino}."),
    },
    "EN_SUCURSAL_DESTINO": {
        DESTINATARIO: Plantilla("Tu paquete llegó a tu ciudad", "El paquete {guia} llegó a {ubicacion}."),
    },
    "EN_REPARTO": {
        DESTINATARIO: Plantilla("Tu paquete sale a entrega hoy", "El paquete {guia} va en ruta a tu domicilio."),
    },
    "ENTREGADO": {
        REMITENTE: Plantilla("Paquete entregado", "El paquete {guia} fue entregado. Recibió: {recibido_por}."),
        DESTINATARIO: Plantilla("Paquete entregado", "Entregamos el paquete {guia}. ¡Gracias por tu confianza!"),
    },
    "INCIDENCIA": {
        REMITENTE: Plantilla("Incidencia con tu envío {guia}", "Tu envío presenta una incidencia: {incidencia}."),
        DESTINATARIO: Plantilla("Incidencia con tu envío {guia}", "Tu envío presenta una incidencia: {incidencia}."),
    },
}


INCIDENCIAS = {
    "CLIENTE_NO_DISPONIBLE": "no había nadie en el domicilio para la recolección; la reprogramaremos",
    "DESTINATARIO_AUSENTE": "no había nadie para recibir el paquete; haremos un nuevo intento",
    "DIRECCION_INCORRECTA": "hay un problema con la dirección; nos pondremos en contacto",
    "PAQUETE_DANADO": "detectamos un daño en el paquete y lo estamos revisando",
    "RETRASO_OPERATIVO": "hay un retraso operativo en la ruta",
    "OTRO": "la estamos atendiendo",
}


def renderizar(plantilla: Plantilla, datos: dict) -> tuple[str, str]:
    seguros = _Seguro(datos)
    return plantilla.asunto.format_map(seguros), " ".join(plantilla.mensaje.format_map(seguros).split())


def canal_para(contacto: dict) -> tuple[str, str] | None:
    """Devuelve (canal, destino) o None si el contacto no tiene medios."""
    if contacto.get("email"):
        return "EMAIL", contacto["email"]
    if contacto.get("telefono"):
        return "SMS", contacto["telefono"]
    return None
