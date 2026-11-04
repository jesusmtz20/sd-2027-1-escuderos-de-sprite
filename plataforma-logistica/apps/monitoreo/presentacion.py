"""Textos que ve el cliente en el rastreo público (lógica pura, sin Django)."""

ETIQUETAS = {
    "CONFIRMADO": "Envío confirmado",
    "RECOLECCION_ASIGNADA": "Recolección programada",
    "RECOLECTADO": "Paquete recolectado",
    "RECIBIDO_EN_SUCURSAL": "Recibido en sucursal de origen",
    "EN_TRANSITO": "En tránsito",
    "EN_SUCURSAL_DESTINO": "En sucursal de destino",
    "EN_REPARTO": "En ruta de entrega",
    "ENTREGADO": "Entregado",
    "INCIDENCIA": "Incidencia",
    "CANCELADO": "Cancelado",
}

_DESCRIPCIONES = {
    "RECOLECCION_ASIGNADA": "Un repartidor pasará a recoger tu paquete a tu domicilio.",
    "RECOLECTADO": "Recogimos tu paquete en el domicilio de origen.",
    "RECIBIDO_EN_SUCURSAL": "Tu paquete llegó a nuestra sucursal de origen.",
    "EN_TRANSITO": "Tu paquete va en camino a la ciudad de destino.",
    "EN_SUCURSAL_DESTINO": "Tu paquete llegó a la sucursal de destino.",
    "EN_REPARTO": "Tu paquete salió a ruta de entrega.",
    "ENTREGADO": "Tu paquete fue entregado.",
    "CANCELADO": "El envío fue cancelado.",
}

_INCIDENCIAS = {
    "CLIENTE_NO_DISPONIBLE": "No pudimos recolectar el paquete: no había nadie en el domicilio. Reprogramaremos.",
    "DESTINATARIO_AUSENTE": "No había nadie para recibir el paquete. Haremos un nuevo intento.",
    "DIRECCION_INCORRECTA": "Hay un problema con la dirección. Nos pondremos en contacto.",
    "PAQUETE_DANADO": "Detectamos un daño en el paquete y lo estamos revisando.",
    "RETRASO_OPERATIVO": "Tu envío presenta un retraso operativo.",
    "OTRO": "Tu envío presenta una incidencia y la estamos atendiendo.",
}


def descripcion_publica(estado: str, *, modalidad: str = "", tipo_incidencia: str = "", recibido_por: str = "") -> str:
    if estado == "CONFIRMADO":
        if modalidad == "ENTREGA_EN_SUCURSAL":
            return "Envío pagado. Lleva tu paquete a la sucursal de origen."
        return "Envío pagado. En breve asignaremos la recolección."
    if estado == "INCIDENCIA":
        return _INCIDENCIAS.get(tipo_incidencia, _INCIDENCIAS["OTRO"])
    if estado == "ENTREGADO" and recibido_por:
        return f"Tu paquete fue entregado. Recibió: {recibido_por}."
    return _DESCRIPCIONES.get(estado, ETIQUETAS.get(estado, estado))


def texto_ubicacion(ubicacion: dict | None) -> str:
    if not ubicacion:
        return ""
    lugar = f"{ubicacion.get('ciudad', '')}, {ubicacion.get('estado', '')}".strip(", ")
    if ubicacion.get("sucursal"):
        return f"{ubicacion['sucursal']} · {lugar}"
    return lugar
