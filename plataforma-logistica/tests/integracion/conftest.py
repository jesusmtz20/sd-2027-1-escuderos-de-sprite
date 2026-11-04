import pytest
from rest_framework.test import APIClient


@pytest.fixture(autouse=True)
def _configuracion_de_pruebas(settings):
    # Sin esperas entre reintentos para que las pruebas sean rápidas.
    settings.REINTENTOS = {"INTENTOS": 3, "ESPERA_BASE_S": 0, "ESPERA_MAXIMA_S": 0}
    settings.PERMITIR_INYECCION_FALLAS = True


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
