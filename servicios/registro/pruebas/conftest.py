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
def sistema(monkeypatch):
    """Cobros, Gestión y Notificaciones simulados en memoria (ver sistema_falso.py)."""
    from registro import clientes

    from .sistema_falso import SistemaFalso

    falso = SistemaFalso()
    falso.conectar(monkeypatch, clientes)
    return falso
