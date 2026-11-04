"""
Configuración del monolito modular de la Plataforma Logística.

Cada módulo de dominio (registro, cobros, gestion_detalles, monitoreo,
notificaciones) tiene su PROPIA base de datos. Así el monolito ya respeta la
regla "cada servicio es dueño de sus datos" y separarlo en microservicios
consiste en mover el código y apuntar cada servicio a su base.
"""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _bool(nombre: str, defecto: bool = False) -> bool:
    return os.environ.get(nombre, str(defecto)).strip().lower() in {"1", "true", "yes", "si", "sí"}


def _int(nombre: str, defecto: int) -> int:
    return int(os.environ.get(nombre, defecto))


def _float(nombre: str, defecto: float) -> float:
    return float(os.environ.get(nombre, defecto))


SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "solo-para-desarrollo-cambiar-en-produccion")
DEBUG = _bool("DJANGO_DEBUG", True)
ALLOWED_HOSTS = [h.strip() for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "*").split(",") if h.strip()]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "drf_spectacular",
    # Módulos del dominio
    "apps.common",
    "apps.registro",
    "apps.cobros",
    "apps.gestion_detalles",
    "apps.monitoreo",
    "apps.notificaciones",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.common.middleware.InyeccionFallasMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# ---------------------------------------------------------------------------
# Bases de datos: una por módulo + "default" para lo propio de Django
# (admin, sesiones, usuarios del panel de administración).
# ---------------------------------------------------------------------------
MODULOS_CON_BASE = ("registro", "cobros", "gestion_detalles", "monitoreo", "notificaciones")

DB_MOTOR = os.environ.get("DB_MOTOR", "postgres").lower()  # "postgres" o "sqlite"
DB_PREFIJO = os.environ.get("DB_PREFIJO", "logistica")
DB_STATEMENT_TIMEOUT_MS = _int("DB_STATEMENT_TIMEOUT_MS", 5000)
DB_LOCK_TIMEOUT_MS = _int("DB_LOCK_TIMEOUT_MS", 3000)


def _base_postgres(nombre: str) -> dict:
    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": nombre,
        "USER": os.environ.get("POSTGRES_USER", "logistica"),
        "PASSWORD": os.environ.get("POSTGRES_PASSWORD", "logistica"),
        "HOST": os.environ.get("POSTGRES_HOST", "localhost"),
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
        "CONN_MAX_AGE": 60,
        "OPTIONS": {
            # Timeouts del lado de la base: ninguna consulta ni bloqueo espera indefinidamente.
            "options": f"-c statement_timeout={DB_STATEMENT_TIMEOUT_MS} -c lock_timeout={DB_LOCK_TIMEOUT_MS}",
            "connect_timeout": 5,
        },
        "TEST": {"NAME": f"test_{nombre}"},
    }


def _base_sqlite(nombre: str) -> dict:
    carpeta = BASE_DIR / "var"
    carpeta.mkdir(exist_ok=True)
    return {"ENGINE": "django.db.backends.sqlite3", "NAME": carpeta / f"{nombre}.sqlite3"}


_crear_base = _base_sqlite if DB_MOTOR == "sqlite" else _base_postgres

DATABASES = {"default": _crear_base(f"{DB_PREFIJO}_core")}
DATABASES.update({modulo: _crear_base(f"{DB_PREFIJO}_{modulo}") for modulo in MODULOS_CON_BASE})

DATABASE_ROUTERS = ["config.db_router.RouterPorModulo"]

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------------------------------------------------------------------------
# Internacionalización
# ---------------------------------------------------------------------------
LANGUAGE_CODE = "es-mx"
TIME_ZONE = "America/Mexico_City"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
WHITENOISE_USE_FINDERS = True  # sirve los estáticos del admin sin correr collectstatic

# ---------------------------------------------------------------------------
# Django REST Framework + documentación OpenAPI
# ---------------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["apps.common.autenticacion.AutenticacionPorEncabezados"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "apps.common.excepciones.manejador_excepciones",
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
        "rest_framework.renderers.BrowsableAPIRenderer",
    ],
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Plataforma Logística de Envíos",
    "DESCRIPTION": (
        "Monolito modular del equipo Escuderos de Sprite. La identidad se simula con los "
        "encabezados X-User-Role (CLIENTE, OPERADOR_SUCURSAL, REPARTIDOR) y X-User-Id. "
        "En la fase distribuida el API Gateway será quien los inyecte."
    ),
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
}

# ---------------------------------------------------------------------------
# Parámetros de resiliencia y del dominio
# ---------------------------------------------------------------------------
REINTENTOS = {
    "INTENTOS": _int("REINTENTOS_INTENTOS", 3),
    "ESPERA_BASE_S": _float("REINTENTOS_ESPERA_BASE_S", 0.2),
    "ESPERA_MAXIMA_S": _float("REINTENTOS_ESPERA_MAXIMA_S", 2.0),
}

# Permite simular fallas con el encabezado X-Simular-Falla (solo para pruebas y demos).
PERMITIR_INYECCION_FALLAS = _bool("PERMITIR_INYECCION_FALLAS", DEBUG)

OUTBOX = {
    "INTERVALO_S": _float("OUTBOX_INTERVALO_S", 5.0),
    "LOTE": _int("OUTBOX_LOTE", 100),
    "MAX_INTENTOS": _int("OUTBOX_MAX_INTENTOS", 10),
}

# Minutos tras los cuales un envío que quedó a medias se considera abandonado.
CONCILIACION_MINUTOS = _int("CONCILIACION_MINUTOS", 10)

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"simple": {"format": "%(asctime)s %(levelname)s [%(name)s] %(message)s"}},
    "handlers": {"consola": {"class": "logging.StreamHandler", "formatter": "simple"}},
    "loggers": {
        "logistica": {"handlers": ["consola"], "level": os.environ.get("NIVEL_LOG", "INFO"), "propagate": False},
    },
}
