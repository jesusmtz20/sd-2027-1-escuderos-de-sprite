"""
Configuración común a los cinco servicios.

Cada servicio tiene su propio `config/settings.py`, que llama a `construir()`
indicando su nombre y sus apps. Todo lo que cambia entre ambientes llega por
variables de entorno (las pone docker-compose.yml).
"""

import os
from pathlib import Path


def _bool(nombre: str, defecto: bool = False) -> bool:
    return os.environ.get(nombre, str(defecto)).strip().lower() in {"1", "true", "yes", "si", "sí"}


def _int(nombre: str, defecto: int) -> int:
    return int(os.environ.get(nombre, defecto))


def _float(nombre: str, defecto: float) -> float:
    return float(os.environ.get(nombre, defecto))


def _base_de_datos(servicio: str, base_dir: Path) -> dict:
    if os.environ.get("DB_MOTOR", "postgres").lower() == "sqlite":
        return {"ENGINE": "django.db.backends.sqlite3", "NAME": base_dir / f"{servicio}.sqlite3"}
    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("POSTGRES_DB", servicio),
        "USER": os.environ.get("POSTGRES_USER", "logistica"),
        "PASSWORD": os.environ.get("POSTGRES_PASSWORD", "logistica"),
        "HOST": os.environ.get("POSTGRES_HOST", "localhost"),
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
        "CONN_MAX_AGE": 60,
        "CONN_HEALTH_CHECKS": True,  # si la base se reinició, descarta la conexión vieja
        "OPTIONS": {
            # Timeouts del lado de la base: ninguna consulta ni bloqueo espera indefinidamente.
            "options": (
                f"-c statement_timeout={_int('DB_STATEMENT_TIMEOUT_MS', 5000)} "
                f"-c lock_timeout={_int('DB_LOCK_TIMEOUT_MS', 3000)}"
            ),
            "connect_timeout": 3,
        },
    }


def construir(*, servicio: str, base_dir: Path, apps: list[str], titulo: str, descripcion: str = "") -> dict:
    debug = _bool("DJANGO_DEBUG", True)
    return {
        "SERVICIO": servicio,
        "BASE_DIR": base_dir,
        "SECRET_KEY": os.environ.get("DJANGO_SECRET_KEY", f"solo-desarrollo-{servicio}"),
        "DEBUG": debug,
        "ALLOWED_HOSTS": [h.strip() for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "*").split(",") if h.strip()],
        "INSTALLED_APPS": [
            "django.contrib.contenttypes",
            "django.contrib.auth",
            "rest_framework",
            "drf_spectacular",
            "logistica_comun",
            *apps,
        ],
        "MIDDLEWARE": [
            "django.middleware.security.SecurityMiddleware",
            "django.middleware.common.CommonMiddleware",
            "logistica_comun.middleware.ContextoPeticionMiddleware",
        ],
        "ROOT_URLCONF": "config.urls",
        "WSGI_APPLICATION": "config.wsgi.application",
        "TEMPLATES": [
            {
                "BACKEND": "django.template.backends.django.DjangoTemplates",
                "DIRS": [],
                "APP_DIRS": True,
                "OPTIONS": {"context_processors": ["django.template.context_processors.request"]},
            }
        ],
        "DATABASES": {"default": _base_de_datos(servicio, base_dir)},
        "DEFAULT_AUTO_FIELD": "django.db.models.BigAutoField",
        "LANGUAGE_CODE": "es-mx",
        "TIME_ZONE": "America/Mexico_City",
        "USE_I18N": True,
        "USE_TZ": True,
        "REST_FRAMEWORK": {
            "DEFAULT_AUTHENTICATION_CLASSES": ["logistica_comun.autenticacion.AutenticacionPorEncabezados"],
            "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
            "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
            "EXCEPTION_HANDLER": "logistica_comun.excepciones.manejador_excepciones",
            "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
            "UNAUTHENTICATED_USER": None,
        },
        "SPECTACULAR_SETTINGS": {
            "TITLE": titulo,
            "DESCRIPTION": descripcion
            or (
                "Servicio de la Plataforma Logística (Escuderos de Sprite). La identidad se simula con "
                "X-User-Role (CLIENTE, OPERADOR_SUCURSAL, REPARTIDOR) y X-User-Id."
            ),
            "VERSION": "2.0.0",
            "SERVE_INCLUDE_SCHEMA": False,
            "COMPONENT_SPLIT_REQUEST": True,
            "PREPROCESSING_HOOKS": ["logistica_comun.esquema.solo_api_publica"],
        },
        # --- Comunicación entre servicios ---------------------------------------
        "TOKEN_INTERNO": os.environ.get("TOKEN_INTERNO", "token-interno-solo-desarrollo"),
        "TIMEOUT_CONEXION_S": _float("TIMEOUT_CONEXION_S", 1.0),
        "TIMEOUT_LECTURA_S": _float("TIMEOUT_LECTURA_S", 3.0),
        "URL_REGISTRO": os.environ.get("URL_REGISTRO", "http://registro:8000"),
        "URL_COBROS": os.environ.get("URL_COBROS", "http://cobros:8000"),
        "URL_GESTION": os.environ.get("URL_GESTION", "http://gestion:8000"),
        "URL_MONITOREO": os.environ.get("URL_MONITOREO", "http://monitoreo:8000"),
        "URL_NOTIFICACIONES": os.environ.get("URL_NOTIFICACIONES", "http://notificaciones:8000"),
        "REINTENTOS": {
            "INTENTOS": _int("REINTENTOS_INTENTOS", 3),
            "ESPERA_BASE_S": _float("REINTENTOS_ESPERA_BASE_S", 0.2),
            "ESPERA_MAXIMA_S": _float("REINTENTOS_ESPERA_MAXIMA_S", 2.0),
        },
        "PERMITIR_INYECCION_FALLAS": _bool("PERMITIR_INYECCION_FALLAS", debug),
        "LOGGING": {
            "version": 1,
            "disable_existing_loggers": False,
            "filters": {"request_id": {"()": "logistica_comun.contexto.FiltroRequestId"}},
            "formatters": {
                "simple": {"format": f"%(asctime)s %(levelname)s [{servicio}] [%(request_id)s] %(name)s: %(message)s"}
            },
            "handlers": {
                "consola": {"class": "logging.StreamHandler", "formatter": "simple", "filters": ["request_id"]}
            },
            "loggers": {
                "logistica": {"handlers": ["consola"], "level": os.environ.get("NIVEL_LOG", "INFO"), "propagate": False}
            },
        },
    }


def cliente(nombre: str, clave_url: str):
    """Crea un ClienteServicio con la URL y los timeouts de settings. Se usa en cada `clientes.py`."""
    from django.conf import settings

    from .http import ClienteServicio

    return ClienteServicio(
        nombre,
        getattr(settings, clave_url),
        token=settings.TOKEN_INTERNO,
        timeout_conexion_s=settings.TIMEOUT_CONEXION_S,
        timeout_lectura_s=settings.TIMEOUT_LECTURA_S,
    )
