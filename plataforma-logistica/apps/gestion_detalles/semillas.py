"""Sucursales (una por estado) y personal de demostración."""

# Ciudad sede de la sucursal de cada estado.
CIUDADES_SEDE = {
    "AGU": "Aguascalientes",
    "BCN": "Tijuana",
    "BCS": "La Paz",
    "CAM": "Campeche",
    "CHP": "Tuxtla Gutiérrez",
    "CHH": "Chihuahua",
    "CMX": "Ciudad de México",
    "COA": "Saltillo",
    "COL": "Colima",
    "DUR": "Durango",
    "GUA": "León",
    "GRO": "Acapulco",
    "HID": "Pachuca",
    "JAL": "Guadalajara",
    "MEX": "Toluca",
    "MIC": "Morelia",
    "MOR": "Cuernavaca",
    "NAY": "Tepic",
    "NLE": "Monterrey",
    "OAX": "Oaxaca",
    "PUE": "Puebla",
    "QUE": "Querétaro",
    "ROO": "Cancún",
    "SLP": "San Luis Potosí",
    "SIN": "Culiacán",
    "SON": "Hermosillo",
    "TAB": "Villahermosa",
    "TAM": "Reynosa",
    "TLA": "Tlaxcala",
    "VER": "Veracruz",
    "YUC": "Mérida",
    "ZAC": "Zacatecas",
}


def codigo_sucursal(estado: str) -> str:
    return f"SUC-{estado}-01"


# identificador: (nombre, rol, estado de su sucursal)
EMPLEADOS_DEMO = {
    "op-cmx-01": ("Ana López", "OPERADOR_SUCURSAL", "CMX"),
    "rep-cmx-01": ("Luis Hernández", "REPARTIDOR", "CMX"),
    "rep-cmx-02": ("María García", "REPARTIDOR", "CMX"),
    "op-yuc-01": ("Jorge Canché", "OPERADOR_SUCURSAL", "YUC"),
    "rep-yuc-01": ("Sofía Pech", "REPARTIDOR", "YUC"),
    "op-jal-01": ("Ricardo Navarro", "OPERADOR_SUCURSAL", "JAL"),
    "rep-jal-01": ("Paola Ramírez", "REPARTIDOR", "JAL"),
    "op-nle-01": ("Daniel Garza", "OPERADOR_SUCURSAL", "NLE"),
    "rep-nle-01": ("Fernanda Treviño", "REPARTIDOR", "NLE"),
}
