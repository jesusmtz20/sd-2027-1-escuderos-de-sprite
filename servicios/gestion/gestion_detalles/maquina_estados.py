"""
Máquina de estados operativa del paquete (lógica pura, sin Django).

Recolección a domicilio:
  CONFIRMADO → RECOLECCION_ASIGNADA → RECOLECTADO → RECIBIDO_EN_SUCURSAL → …
Entrega en sucursal (el cliente lleva el paquete):
  CONFIRMADO → RECIBIDO_EN_SUCURSAL → …
Tramo común:
  … → EN_TRANSITO → EN_SUCURSAL_DESTINO → EN_REPARTO → ENTREGADO
  (si origen y destino comparten sucursal: RECIBIDO_EN_SUCURSAL → EN_REPARTO)

INCIDENCIA puede ocurrir en recolección, tránsito o reparto; un operador la
resuelve devolviendo el paquete a un estado seguro.

CANCELADO: el cliente puede cancelar mientras el paquete no esté en manos de
la empresa (antes de RECOLECTADO o de RECIBIDO_EN_SUCURSAL).
"""

from dataclasses import dataclass, field

from logistica_comun.errores import Prohibido, TransicionNoPermitida


class Estado:
    CONFIRMADO = "CONFIRMADO"
    RECOLECCION_ASIGNADA = "RECOLECCION_ASIGNADA"
    RECOLECTADO = "RECOLECTADO"
    RECIBIDO_EN_SUCURSAL = "RECIBIDO_EN_SUCURSAL"
    EN_TRANSITO = "EN_TRANSITO"
    EN_SUCURSAL_DESTINO = "EN_SUCURSAL_DESTINO"
    EN_REPARTO = "EN_REPARTO"
    ENTREGADO = "ENTREGADO"
    INCIDENCIA = "INCIDENCIA"
    CANCELADO = "CANCELADO"

    TODOS = (
        CONFIRMADO,
        RECOLECCION_ASIGNADA,
        RECOLECTADO,
        RECIBIDO_EN_SUCURSAL,
        EN_TRANSITO,
        EN_SUCURSAL_DESTINO,
        EN_REPARTO,
        ENTREGADO,
        INCIDENCIA,
        CANCELADO,
    )
    FINALES = (ENTREGADO, CANCELADO)


class Modalidad:
    RECOLECCION_DOMICILIO = "RECOLECCION_DOMICILIO"
    ENTREGA_EN_SUCURSAL = "ENTREGA_EN_SUCURSAL"
    TODAS = (RECOLECCION_DOMICILIO, ENTREGA_EN_SUCURSAL)


class Lado:
    """Quién, además del rol, puede ejecutar la transición."""

    ORIGEN = "ORIGEN"  # operador de la sucursal de origen
    DESTINO = "DESTINO"  # operador de la sucursal de destino
    ASIGNADO = "ASIGNADO"  # el repartidor asignado al paquete
    INVOLUCRADO = "INVOLUCRADO"  # repartidor asignado u operador de origen/destino


OPERADOR = "OPERADOR_SUCURSAL"
REPARTIDOR = "REPARTIDOR"

TIPOS_INCIDENCIA = {
    "CLIENTE_NO_DISPONIBLE": "No había nadie para entregar el paquete en la recolección",
    "DESTINATARIO_AUSENTE": "No había nadie para recibir el paquete",
    "DIRECCION_INCORRECTA": "La dirección es incorrecta o está incompleta",
    "PAQUETE_DANADO": "El paquete presenta daños",
    "RETRASO_OPERATIVO": "Retraso operativo en la ruta",
    "OTRO": "Otra incidencia",
}

# Estado al que vuelve el paquete cuando un operador resuelve la incidencia.
RETORNO_DE_INCIDENCIA = {
    Estado.RECOLECCION_ASIGNADA: (Estado.CONFIRMADO, Lado.ORIGEN),  # se reprograma la recolección
    Estado.EN_TRANSITO: (Estado.EN_TRANSITO, Lado.DESTINO),  # continúa el viaje
    Estado.EN_REPARTO: (Estado.EN_SUCURSAL_DESTINO, Lado.DESTINO),  # regresa a sucursal para reintento
}


@dataclass(frozen=True)
class Regla:
    roles: frozenset
    lado: str
    requiere: frozenset = field(default_factory=frozenset)  # campos obligatorios en la acción
    modalidad: str | None = None  # solo aplica a esta modalidad
    solo_mismo_hub: bool | None = None  # True: solo si origen y destino comparten sucursal; False: solo si no


_R = Regla
TRANSICIONES: dict[tuple[str, str], Regla] = {
    # Recolección a domicilio
    (Estado.CONFIRMADO, Estado.RECOLECCION_ASIGNADA): _R(
        frozenset({OPERADOR}), Lado.ORIGEN, frozenset({"repartidor_id"}), Modalidad.RECOLECCION_DOMICILIO
    ),
    (Estado.RECOLECCION_ASIGNADA, Estado.RECOLECTADO): _R(
        frozenset({REPARTIDOR}), Lado.ASIGNADO, modalidad=Modalidad.RECOLECCION_DOMICILIO
    ),
    (Estado.RECOLECTADO, Estado.RECIBIDO_EN_SUCURSAL): _R(
        frozenset({OPERADOR}), Lado.ORIGEN, modalidad=Modalidad.RECOLECCION_DOMICILIO
    ),
    # Entrega en sucursal
    (Estado.CONFIRMADO, Estado.RECIBIDO_EN_SUCURSAL): _R(
        frozenset({OPERADOR}), Lado.ORIGEN, modalidad=Modalidad.ENTREGA_EN_SUCURSAL
    ),
    # Tramo común
    (Estado.RECIBIDO_EN_SUCURSAL, Estado.EN_TRANSITO): _R(frozenset({OPERADOR}), Lado.ORIGEN, solo_mismo_hub=False),
    (Estado.EN_TRANSITO, Estado.EN_SUCURSAL_DESTINO): _R(frozenset({OPERADOR}), Lado.DESTINO),
    (Estado.EN_SUCURSAL_DESTINO, Estado.EN_REPARTO): _R(
        frozenset({OPERADOR}), Lado.DESTINO, frozenset({"repartidor_id"})
    ),
    (Estado.RECIBIDO_EN_SUCURSAL, Estado.EN_REPARTO): _R(
        frozenset({OPERADOR}), Lado.DESTINO, frozenset({"repartidor_id"}), solo_mismo_hub=True
    ),
    (Estado.EN_REPARTO, Estado.ENTREGADO): _R(frozenset({REPARTIDOR}), Lado.ASIGNADO, frozenset({"recibido_por"})),
    # Incidencias
    (Estado.RECOLECCION_ASIGNADA, Estado.INCIDENCIA): _R(
        frozenset({OPERADOR, REPARTIDOR}), Lado.INVOLUCRADO, frozenset({"tipo_incidencia"})
    ),
    (Estado.EN_TRANSITO, Estado.INCIDENCIA): _R(
        frozenset({OPERADOR}), Lado.INVOLUCRADO, frozenset({"tipo_incidencia"})
    ),
    (Estado.EN_REPARTO, Estado.INCIDENCIA): _R(
        frozenset({OPERADOR, REPARTIDOR}), Lado.INVOLUCRADO, frozenset({"tipo_incidencia"})
    ),
}


def estados_cancelables_por_cliente(modalidad: str) -> tuple[str, ...]:
    if modalidad == Modalidad.RECOLECCION_DOMICILIO:
        return (Estado.CONFIRMADO, Estado.RECOLECCION_ASIGNADA)
    return (Estado.CONFIRMADO,)


def puede_cancelar_cliente(estado: str, modalidad: str) -> bool:
    return estado in estados_cancelables_por_cliente(modalidad)


def siguientes_estados(estado_actual: str, modalidad: str, mismo_hub: bool, estado_antes_incidencia: str = "") -> list:
    """Estados a los que se puede avanzar (útil para mostrar acciones disponibles)."""
    if estado_actual == Estado.INCIDENCIA:
        retorno = RETORNO_DE_INCIDENCIA.get(estado_antes_incidencia)
        return [retorno[0]] if retorno else []
    return [
        destino
        for (origen, destino), regla in TRANSICIONES.items()
        if origen == estado_actual
        and (regla.modalidad is None or regla.modalidad == modalidad)
        and (regla.solo_mismo_hub is None or regla.solo_mismo_hub == mismo_hub)
    ]


def validar_transicion(
    estado_actual: str,
    nuevo_estado: str,
    *,
    modalidad: str,
    rol: str,
    mismo_hub: bool,
    estado_antes_incidencia: str = "",
) -> Regla:
    """Devuelve la regla que autoriza la transición o lanza el error correspondiente."""
    if nuevo_estado not in Estado.TODOS:
        raise TransicionNoPermitida(f"Estado desconocido: {nuevo_estado}.")
    if nuevo_estado == Estado.CANCELADO:
        raise TransicionNoPermitida("La cancelación la solicita el cliente desde el servicio de Registro.")
    if estado_actual in Estado.FINALES:
        raise TransicionNoPermitida(f"El envío ya está {estado_actual}; no admite más cambios.")

    if estado_actual == Estado.INCIDENCIA:
        retorno = RETORNO_DE_INCIDENCIA.get(estado_antes_incidencia)
        if retorno is None or nuevo_estado != retorno[0]:
            esperado = retorno[0] if retorno else "ninguno"
            raise TransicionNoPermitida(f"Para resolver esta incidencia el siguiente estado debe ser {esperado}.")
        regla = Regla(frozenset({OPERADOR}), retorno[1])
    else:
        regla = TRANSICIONES.get((estado_actual, nuevo_estado))
        if regla is None or (regla.modalidad and regla.modalidad != modalidad):
            raise TransicionNoPermitida(f"No se puede pasar de {estado_actual} a {nuevo_estado}.")
        if regla.solo_mismo_hub is not None and regla.solo_mismo_hub != mismo_hub:
            if mismo_hub:
                motivo = "origen y destino comparten sucursal: asigna directamente un repartidor (EN_REPARTO)."
            else:
                motivo = "origen y destino están en sucursales distintas: primero debe viajar (EN_TRANSITO)."
            raise TransicionNoPermitida(f"No se puede pasar de {estado_actual} a {nuevo_estado}; {motivo}")

    if rol not in regla.roles:
        raise Prohibido(f"El rol {rol} no puede registrar el estado {nuevo_estado}.")
    return regla
