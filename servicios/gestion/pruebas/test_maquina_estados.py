"""Máquina de estados del paquete (lógica pura): qué transición, quién la hace y en qué modalidad."""

import pytest

from gestion_detalles import maquina_estados as me
from logistica_comun.errores import Prohibido, TransicionNoPermitida

E, M = me.Estado, me.Modalidad
OPERADOR, REPARTIDOR = "OPERADOR_SUCURSAL", "REPARTIDOR"


@pytest.mark.parametrize(
    "actual, nuevo, modalidad, rol, mismo_hub",
    [
        (E.CONFIRMADO, E.RECOLECCION_ASIGNADA, M.RECOLECCION_DOMICILIO, OPERADOR, False),
        (E.RECOLECCION_ASIGNADA, E.RECOLECTADO, M.RECOLECCION_DOMICILIO, REPARTIDOR, False),
        (E.RECOLECTADO, E.RECIBIDO_EN_SUCURSAL, M.RECOLECCION_DOMICILIO, OPERADOR, False),
        (E.CONFIRMADO, E.RECIBIDO_EN_SUCURSAL, M.ENTREGA_EN_SUCURSAL, OPERADOR, False),
        (E.RECIBIDO_EN_SUCURSAL, E.EN_TRANSITO, M.ENTREGA_EN_SUCURSAL, OPERADOR, False),
        (E.RECIBIDO_EN_SUCURSAL, E.EN_REPARTO, M.ENTREGA_EN_SUCURSAL, OPERADOR, True),
        (E.EN_TRANSITO, E.EN_SUCURSAL_DESTINO, M.ENTREGA_EN_SUCURSAL, OPERADOR, False),
        (E.EN_SUCURSAL_DESTINO, E.EN_REPARTO, M.ENTREGA_EN_SUCURSAL, OPERADOR, False),
        (E.EN_REPARTO, E.ENTREGADO, M.ENTREGA_EN_SUCURSAL, REPARTIDOR, False),
        (E.EN_REPARTO, E.INCIDENCIA, M.ENTREGA_EN_SUCURSAL, REPARTIDOR, False),
    ],
)
def test_transiciones_validas(actual, nuevo, modalidad, rol, mismo_hub):
    assert me.validar_transicion(actual, nuevo, modalidad=modalidad, rol=rol, mismo_hub=mismo_hub)


@pytest.mark.parametrize(
    "actual, nuevo, modalidad, mismo_hub",
    [
        (E.CONFIRMADO, E.ENTREGADO, M.RECOLECCION_DOMICILIO, False),  # salto de estados
        (E.CONFIRMADO, E.RECOLECCION_ASIGNADA, M.ENTREGA_EN_SUCURSAL, False),  # modalidad equivocada
        (E.CONFIRMADO, E.RECIBIDO_EN_SUCURSAL, M.RECOLECCION_DOMICILIO, False),  # falta recolectar
        (E.RECIBIDO_EN_SUCURSAL, E.EN_TRANSITO, M.ENTREGA_EN_SUCURSAL, True),  # misma sucursal: sin tránsito
        (E.RECIBIDO_EN_SUCURSAL, E.EN_REPARTO, M.ENTREGA_EN_SUCURSAL, False),  # sucursales distintas: debe viajar
        (E.ENTREGADO, E.EN_REPARTO, M.ENTREGA_EN_SUCURSAL, False),  # estado final
        (E.CONFIRMADO, E.CANCELADO, M.ENTREGA_EN_SUCURSAL, False),  # la cancelación la pide el cliente
    ],
)
def test_transiciones_invalidas(actual, nuevo, modalidad, mismo_hub):
    with pytest.raises(TransicionNoPermitida):
        me.validar_transicion(actual, nuevo, modalidad=modalidad, rol=OPERADOR, mismo_hub=mismo_hub)


@pytest.mark.parametrize(
    "actual, nuevo, rol",
    [
        (E.CONFIRMADO, E.RECOLECCION_ASIGNADA, REPARTIDOR),
        (E.RECOLECCION_ASIGNADA, E.RECOLECTADO, OPERADOR),
        (E.EN_REPARTO, E.ENTREGADO, OPERADOR),
        (E.EN_TRANSITO, E.INCIDENCIA, REPARTIDOR),
    ],
)
def test_rol_equivocado(actual, nuevo, rol):
    with pytest.raises(Prohibido):
        me.validar_transicion(actual, nuevo, modalidad=M.RECOLECCION_DOMICILIO, rol=rol, mismo_hub=False)


@pytest.mark.parametrize(
    "antes, regreso",
    [(E.RECOLECCION_ASIGNADA, E.CONFIRMADO), (E.EN_TRANSITO, E.EN_TRANSITO), (E.EN_REPARTO, E.EN_SUCURSAL_DESTINO)],
)
def test_resolver_incidencia(antes, regreso):
    assert me.validar_transicion(
        E.INCIDENCIA,
        regreso,
        modalidad=M.RECOLECCION_DOMICILIO,
        rol=OPERADOR,
        mismo_hub=False,
        estado_antes_incidencia=antes,
    )
    with pytest.raises(TransicionNoPermitida):
        me.validar_transicion(
            E.INCIDENCIA,
            E.ENTREGADO,
            modalidad=M.RECOLECCION_DOMICILIO,
            rol=OPERADOR,
            mismo_hub=False,
            estado_antes_incidencia=antes,
        )


@pytest.mark.parametrize(
    "estado, modalidad, puede",
    [
        (E.CONFIRMADO, M.RECOLECCION_DOMICILIO, True),
        (E.RECOLECCION_ASIGNADA, M.RECOLECCION_DOMICILIO, True),
        (E.RECOLECTADO, M.RECOLECCION_DOMICILIO, False),  # ya lo tiene un repartidor
        (E.CONFIRMADO, M.ENTREGA_EN_SUCURSAL, True),
        (E.RECIBIDO_EN_SUCURSAL, M.ENTREGA_EN_SUCURSAL, False),  # ya lo recibió la sucursal
    ],
)
def test_regla_de_cancelacion_del_cliente(estado, modalidad, puede):
    assert me.puede_cancelar_cliente(estado, modalidad) is puede
