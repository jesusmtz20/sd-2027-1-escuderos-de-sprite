import pytest
from rest_framework.test import APIClient

TOKEN_PRUEBAS = "token-de-pruebas"


@pytest.fixture(autouse=True)
def _configuracion_de_pruebas(settings):
    settings.TOKEN_INTERNO = TOKEN_PRUEBAS
    settings.PERMITIR_INYECCION_FALLAS = True
    settings.REINTENTOS = {"INTENTOS": 3, "ESPERA_BASE_S": 0, "ESPERA_MAXIMA_S": 0}


@pytest.fixture
def como():
    """como("OPERADOR_SUCURSAL", "op-cmx-01") → cliente HTTP con esos encabezados de identidad."""

    def _como(rol: str, identificador: str) -> APIClient:
        api = APIClient()
        api.credentials(HTTP_X_USER_ROLE=rol, HTTP_X_USER_ID=identificador)
        return api

    return _como


@pytest.fixture
def cliente(como):
    return como("CLIENTE", "cli-102")


@pytest.fixture
def anonimo():
    return APIClient()


@pytest.fixture
def interno():
    """Cliente HTTP que se presenta como otro servicio."""
    api = APIClient()
    api.credentials(HTTP_X_TOKEN_INTERNO=TOKEN_PRUEBAS)
    return api


@pytest.fixture
def registrar(interno):
    """Da de alta un envío pagado, como lo haría Registro por la API interna. Regresa la guía."""
    import uuid

    from logistica_comun.geografia import region_de

    def _registrar(*, origen="CMX", destino="YUC", modalidad="RECOLECCION_DOMICILIO") -> str:
        guia = f"MX-{origen}-{destino}-2026-{uuid.uuid4().hex[:8].upper()}"
        respuesta = interno.post(
            "/interno/envios/",
            {
                "envio_id": str(uuid.uuid4()),
                "guia": guia,
                "modalidad": modalidad,
                "servicio": "ESTANDAR",
                "origen_estado": origen,
                "origen_ciudad": "Ciudad de México" if origen == "CMX" else "Origen",
                "destino_estado": destino,
                "destino_ciudad": "Mérida" if destino == "YUC" else "Destino",
                "peso_facturable_kg": "3.5",
                "region": region_de(origen),
            },
            format="json",
        )
        assert respuesta.status_code == 201, respuesta.json()
        return guia

    return _registrar


@pytest.fixture(autouse=True)
def registro_simulado(monkeypatch):
    """Registro (dueño de los datos personales) simulado: responde los datos logísticos."""
    from gestion_detalles import clientes

    estado = {"caido": False}

    def obtener_datos_logisticos(guia):
        if estado["caido"]:
            from logistica_comun.errores import ServicioNoDisponible

            raise ServicioNoDisponible("Registro no está disponible.")
        return {
            "recoleccion": {
                "contacto": "Ana Torres",
                "telefono": "5512345678",
                "direccion": "Av. Insurgentes Sur 1602",
            },
            "entrega": {"contacto": "Carlos Pérez", "telefono": "9991234567", "direccion": "Calle 60 491, Mérida"},
            "contenido": "Libros",
        }

    monkeypatch.setattr(clientes, "obtener_datos_logisticos", obtener_datos_logisticos)
    return estado
