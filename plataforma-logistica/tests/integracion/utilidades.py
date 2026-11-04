import uuid

from django.core.management import call_command

TARJETA_APROBADA = "4242424242424242"
TARJETA_DECLINADA = "4000000000000002"
TARJETA_FONDOS_INSUFICIENTES = "4000000000009995"
TARJETA_TIEMPO_AGOTADO = "4000000000000119"


def datos_envio(
    *,
    modalidad="RECOLECCION_DOMICILIO",
    origen_estado="CMX",
    destino_estado="YUC",
    numero_tarjeta=TARJETA_APROBADA,
    servicio="ESTANDAR",
) -> dict:
    return {
        "remitente": {"nombre": "Ana Torres", "email": "ana@example.com", "telefono": "55 1234 5678"},
        "origen": {
            "calle": "Av. Insurgentes Sur",
            "numero": "1602",
            "colonia": "Crédito Constructor",
            "ciudad": "Ciudad de México",
            "estado": origen_estado,
            "codigo_postal": "03940",
        },
        "destinatario": {"nombre": "Carlos Pérez", "telefono": "9991234567"},
        "destino": {
            "calle": "Calle 60",
            "numero": "491",
            "colonia": "Centro",
            "ciudad": "Mérida",
            "estado": destino_estado,
            "codigo_postal": "97000",
            "referencias": "Portón verde",
        },
        "paquete": {
            "peso_kg": "3.2",
            "largo_cm": "30",
            "ancho_cm": "20",
            "alto_cm": "15",
            "descripcion_contenido": "Libros",
            "valor_declarado": "0",
        },
        "servicio": servicio,
        "modalidad": modalidad,
        "pago": {"numero_tarjeta": numero_tarjeta, "titular": "ANA TORRES", "expiracion": "12/30", "cvv": "123"},
    }


def crear_envio(api, datos, clave=None, **encabezados):
    return api.post(
        "/api/v1/envios/", datos, format="json", HTTP_IDEMPOTENCY_KEY=clave or str(uuid.uuid4()), **encabezados
    )


def crear_envio_confirmado(api, **opciones) -> str:
    respuesta = crear_envio(api, datos_envio(**opciones))
    assert respuesta.status_code == 201, respuesta.json()
    return respuesta.json()["guia"]


def avanzar(api, guia, estado, **extra):
    return api.post(f"/api/v1/operaciones/envios/{guia}/eventos/", {"estado": estado, **extra}, format="json")


def procesar_outbox():
    call_command("procesar_outbox", verbosity=0)
