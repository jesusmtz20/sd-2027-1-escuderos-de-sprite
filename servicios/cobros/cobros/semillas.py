"""Tarifas y recargos iniciales (MXN). Inspirados en el esquema de zonas de DHL/FedEx."""

from decimal import Decimal as D

# (servicio, zona): (precio_base primer kg, precio por kg adicional, días hábiles)
TARIFAS = {
    ("ESTANDAR", 1): (D("120.00"), D("18.00"), 2),
    ("ESTANDAR", 2): (D("150.00"), D("22.00"), 3),
    ("ESTANDAR", 3): (D("185.00"), D("28.00"), 4),
    ("ESTANDAR", 4): (D("220.00"), D("34.00"), 5),
    ("EXPRESS", 1): (D("190.00"), D("28.00"), 1),
    ("EXPRESS", 2): (D("240.00"), D("35.00"), 1),
    ("EXPRESS", 3): (D("295.00"), D("45.00"), 2),
    ("EXPRESS", 4): (D("350.00"), D("55.00"), 2),
}

# codigo: (descripción, porcentaje, monto fijo, mínimo)
RECARGOS = {
    "COMBUSTIBLE": ("Recargo por combustible sobre el flete", D("0.1500"), D("0"), D("0")),
    "RECOLECCION_DOMICILIO": ("Recolección del paquete en el domicilio del remitente", D("0"), D("65.00"), D("0")),
    "SEGURO": ("Seguro opcional sobre el valor declarado", D("0.0150"), D("0"), D("30.00")),
}
