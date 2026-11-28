"""
Cálculo de tarifas al estilo DHL / FedEx (lógica pura, sin Django).

  1. Peso volumétrico = largo × ancho × alto (cm) / 5000.
  2. Peso facturable = el mayor entre el real y el volumétrico, redondeado
     hacia arriba al siguiente medio kilo.
  3. Flete = precio base (primer kilo) + precio por kilo adicional, según el
     servicio (ESTANDAR / EXPRESS) y la zona (1 a 4).
  4. Recargos: combustible (% del flete), recolección a domicilio (fijo) y
     seguro opcional (% del valor declarado con mínimo).
  5. IVA del 16 % sobre el subtotal.

Los importes de la tarifa y los recargos se guardan en la base de Cobros
(dueño de los costos del negocio); aquí solo vive la fórmula.
"""

from dataclasses import dataclass
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal

from logistica_comun.errores import DatosInvalidos

DIVISOR_VOLUMETRICO = Decimal("5000")
PESO_MAXIMO_KG = Decimal("70")
LADO_MAXIMO_CM = Decimal("120")
VALOR_DECLARADO_MAXIMO = Decimal("100000")
TASA_IVA = Decimal("0.16")
CENTAVO = Decimal("0.01")
MEDIO_KILO = Decimal("0.5")


class Servicio:
    ESTANDAR = "ESTANDAR"
    EXPRESS = "EXPRESS"
    TODOS = (ESTANDAR, EXPRESS)


class CodigoRecargo:
    COMBUSTIBLE = "COMBUSTIBLE"
    RECOLECCION_DOMICILIO = "RECOLECCION_DOMICILIO"
    SEGURO = "SEGURO"


@dataclass(frozen=True)
class Paquete:
    peso_kg: Decimal
    largo_cm: Decimal
    ancho_cm: Decimal
    alto_cm: Decimal


@dataclass(frozen=True)
class TarifaZona:
    precio_base: Decimal  # incluye el primer kilo
    precio_kg_adicional: Decimal
    dias_habiles: int


@dataclass(frozen=True)
class Recargo:
    porcentaje: Decimal = Decimal("0")
    monto_fijo: Decimal = Decimal("0")
    minimo: Decimal = Decimal("0")


def _dinero(valor: Decimal) -> Decimal:
    return valor.quantize(CENTAVO, rounding=ROUND_HALF_UP)


def validar_paquete(paquete: Paquete) -> None:
    errores = {}
    if paquete.peso_kg <= 0:
        errores["peso_kg"] = "Debe ser mayor a 0."
    elif paquete.peso_kg > PESO_MAXIMO_KG:
        errores["peso_kg"] = f"El máximo por paquete es {PESO_MAXIMO_KG} kg."
    for campo in ("largo_cm", "ancho_cm", "alto_cm"):
        valor = getattr(paquete, campo)
        if valor <= 0:
            errores[campo] = "Debe ser mayor a 0."
        elif valor > LADO_MAXIMO_CM:
            errores[campo] = f"Ningún lado puede medir más de {LADO_MAXIMO_CM} cm."
    if errores:
        raise DatosInvalidos("El paquete no cumple las restricciones de envío.", detalles=errores)


def peso_volumetrico(paquete: Paquete) -> Decimal:
    volumen = paquete.largo_cm * paquete.ancho_cm * paquete.alto_cm
    return (volumen / DIVISOR_VOLUMETRICO).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)


def peso_facturable(paquete: Paquete) -> Decimal:
    mayor = max(paquete.peso_kg, peso_volumetrico(paquete))
    medios_kilos = (mayor / MEDIO_KILO).to_integral_value(rounding=ROUND_CEILING)
    return max(medios_kilos * MEDIO_KILO, Decimal("1.0"))  # se cobra al menos 1 kg


def calcular_cotizacion(
    *,
    zona: int,
    servicio: str,
    paquete: Paquete,
    tarifa: TarifaZona,
    recargos: dict[str, Recargo],
    recoleccion_domicilio: bool,
    valor_declarado: Decimal = Decimal("0"),
) -> dict:
    validar_paquete(paquete)
    if valor_declarado < 0 or valor_declarado > VALOR_DECLARADO_MAXIMO:
        raise DatosInvalidos(f"El valor declarado debe estar entre 0 y {VALOR_DECLARADO_MAXIMO}.")

    volumetrico = peso_volumetrico(paquete)
    facturable = peso_facturable(paquete)
    kilos_adicionales = facturable - Decimal("1")

    flete = _dinero(tarifa.precio_base + tarifa.precio_kg_adicional * kilos_adicionales)

    combustible = recargos.get(CodigoRecargo.COMBUSTIBLE, Recargo())
    cargo_combustible = _dinero(flete * combustible.porcentaje)

    cargo_recoleccion = Decimal("0.00")
    if recoleccion_domicilio:
        cargo_recoleccion = _dinero(recargos.get(CodigoRecargo.RECOLECCION_DOMICILIO, Recargo()).monto_fijo)

    cargo_seguro = Decimal("0.00")
    if valor_declarado > 0:
        seguro = recargos.get(CodigoRecargo.SEGURO, Recargo())
        cargo_seguro = _dinero(max(valor_declarado * seguro.porcentaje, seguro.minimo))

    subtotal = flete + cargo_combustible + cargo_recoleccion + cargo_seguro
    iva = _dinero(subtotal * TASA_IVA)
    total = subtotal + iva

    return {
        "servicio": servicio,
        "zona": zona,
        "dias_habiles_estimados": tarifa.dias_habiles,
        "peso_real_kg": str(paquete.peso_kg),
        "peso_volumetrico_kg": str(volumetrico),
        "peso_facturable_kg": str(facturable),
        "desglose": {
            "flete": str(flete),
            "recargo_combustible": str(cargo_combustible),
            "recoleccion_domicilio": str(cargo_recoleccion),
            "seguro": str(cargo_seguro),
            "subtotal": str(subtotal),
            "iva": str(iva),
        },
        "total": str(total),
        "moneda": "MXN",
    }
