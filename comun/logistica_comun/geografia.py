"""
Catálogo de estados de México (códigos ISO 3166-2:MX), regiones y zonas tarifarias.

Es información de referencia estática y sin dueño de negocio, por eso vive en
`common` y no en un módulo. No depende de Django.
"""

import unicodedata
from collections import deque

ESTADOS = {
    "AGU": "Aguascalientes",
    "BCN": "Baja California",
    "BCS": "Baja California Sur",
    "CAM": "Campeche",
    "CHP": "Chiapas",
    "CHH": "Chihuahua",
    "CMX": "Ciudad de México",
    "COA": "Coahuila",
    "COL": "Colima",
    "DUR": "Durango",
    "GUA": "Guanajuato",
    "GRO": "Guerrero",
    "HID": "Hidalgo",
    "JAL": "Jalisco",
    "MEX": "Estado de México",
    "MIC": "Michoacán",
    "MOR": "Morelos",
    "NAY": "Nayarit",
    "NLE": "Nuevo León",
    "OAX": "Oaxaca",
    "PUE": "Puebla",
    "QUE": "Querétaro",
    "ROO": "Quintana Roo",
    "SLP": "San Luis Potosí",
    "SIN": "Sinaloa",
    "SON": "Sonora",
    "TAB": "Tabasco",
    "TAM": "Tamaulipas",
    "TLA": "Tlaxcala",
    "VER": "Veracruz",
    "YUC": "Yucatán",
    "ZAC": "Zacatecas",
}

# Abreviaturas comunes que también aceptamos como entrada.
ALIAS = {
    "CDMX": "CMX",
    "DF": "CMX",
    "EDOMEX": "MEX",
    "EDOMX": "MEX",
    "QROO": "ROO",
    "NL": "NLE",
    "BC": "BCN",
    "QRO": "QUE",
    "GTO": "GUA",
}

# Regiones logísticas: agrupan estados para calcular zonas y, en la fase
# distribuida, para fragmentar las bases de datos geográficamente.
REGIONES = {
    "NOROESTE": ("BCN", "BCS", "SON", "SIN"),
    "NORESTE": ("CHH", "COA", "DUR", "NLE", "TAM"),
    "OCCIDENTE": ("JAL", "NAY", "COL", "MIC", "AGU", "ZAC"),
    "CENTRO": ("CMX", "MEX", "MOR", "HID", "TLA", "PUE", "QUE", "GUA", "SLP"),
    "SUR": ("GRO", "OAX", "CHP"),
    "SURESTE": ("VER", "TAB", "CAM", "YUC", "ROO"),
}

_COLINDANCIAS = (
    ("NOROESTE", "NORESTE"),
    ("NOROESTE", "OCCIDENTE"),
    ("NORESTE", "OCCIDENTE"),
    ("NORESTE", "CENTRO"),
    ("NORESTE", "SURESTE"),
    ("OCCIDENTE", "CENTRO"),
    ("OCCIDENTE", "SUR"),
    ("CENTRO", "SUR"),
    ("CENTRO", "SURESTE"),
    ("SUR", "SURESTE"),
)

_REGION_DE_ESTADO = {estado: region for region, estados in REGIONES.items() for estado in estados}


def _sin_acentos(texto: str) -> str:
    descompuesto = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in descompuesto if not unicodedata.combining(c))


def _clave(texto: str) -> str:
    return "".join(_sin_acentos(texto).upper().split()).replace(".", "")


_POR_NOMBRE = {_clave(nombre): codigo for codigo, nombre in ESTADOS.items()}


def normalizar_estado(valor: str) -> str:
    """Acepta el código ISO ('YUC'), un alias ('CDMX') o el nombre ('Yucatán') y regresa el código ISO."""
    if not valor or not isinstance(valor, str):
        raise ValueError("El estado es obligatorio.")
    clave = _clave(valor)
    if clave in ESTADOS:
        return clave
    if clave in ALIAS:
        return ALIAS[clave]
    if clave in _POR_NOMBRE:
        return _POR_NOMBRE[clave]
    raise ValueError(f"Estado desconocido: '{valor}'. Usa el código ISO de 3 letras, p. ej. CMX, JAL, YUC.")


def nombre_estado(codigo: str) -> str:
    return ESTADOS[codigo]


def region_de(codigo: str) -> str:
    return _REGION_DE_ESTADO[codigo]


def _distancia_regiones(origen: str, destino: str) -> int:
    vecinos: dict[str, set[str]] = {region: set() for region in REGIONES}
    for a, b in _COLINDANCIAS:
        vecinos[a].add(b)
        vecinos[b].add(a)
    visitados = {origen: 0}
    cola = deque([origen])
    while cola:
        actual = cola.popleft()
        if actual == destino:
            return visitados[actual]
        for vecino in vecinos[actual]:
            if vecino not in visitados:
                visitados[vecino] = visitados[actual] + 1
                cola.append(vecino)
    raise ValueError("Regiones no conectadas")


def calcular_zona(origen: str, destino: str) -> int:
    """
    Zona tarifaria, al estilo de las paqueterías comerciales:
      1 = mismo estado, 2 = misma región, 3 = región colindante, 4 = resto del país.
    """
    if origen == destino:
        return 1
    region_origen, region_destino = region_de(origen), region_de(destino)
    if region_origen == region_destino:
        return 2
    return 3 if _distancia_regiones(region_origen, region_destino) == 1 else 4
