"""Configuración del micro de Catálogo.

Toda la configuración entra por variables de entorno (conventions.md §6).
En local se puede usar un fichero `.env` en la raíz (no se sube al repo).
"""
import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from pymongo.uri_parser import parse_uri

BASE_DIR = Path(__file__).resolve().parent.parent

try:  # Solo para desarrollo local: en la imagen no hay .env.
    from dotenv import load_dotenv

    load_dotenv(BASE_DIR / ".env")
except ImportError:  # pragma: no cover
    pass


def env_list(name, default=""):
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


ENV = os.environ.get("ENV", "local")
IS_PROD = ENV == "prod"

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY")
if not SECRET_KEY:
    if IS_PROD:
        raise ImproperlyConfigured("DJANGO_SECRET_KEY es obligatoria con ENV=prod")
    SECRET_KEY = "insecure-dev-key-solo-para-local"

DEBUG = os.environ.get("DJANGO_DEBUG", "0") == "1"
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")

INSTALLED_APPS = [
    # Sin django.contrib.auth: los usuarios son de Auth y llegan en el token.
    "rest_framework",
    "drf_spectacular",
    "catalogue",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
APPEND_SLASH = False

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {"context_processors": ["django.template.context_processors.request"]},
    }
]

# --- MongoDB -----------------------------------------------------------------
MONGODB_URI = os.environ.get("MONGODB_URI")
if not MONGODB_URI:
    if IS_PROD:
        raise ImproperlyConfigured("MONGODB_URI es obligatoria con ENV=prod")
    MONGODB_URI = "mongodb://localhost:27017/buks_catalogue"

# Las URI de Docker y de Atlas no llevan la base en la ruta; por eso va en su propia variable.
MONGODB_DB_NAME = (
    os.environ.get("MONGODB_DB_NAME") or parse_uri(MONGODB_URI)["database"] or "buks_catalogue"
)

DATABASES = {
    "default": {
        "ENGINE": "django_mongodb_backend",
        "HOST": MONGODB_URI,
        "NAME": MONGODB_DB_NAME,
        "OPTIONS": {
            "serverSelectionTimeoutMS": int(os.environ.get("CATALOGUE_MONGODB_TIMEOUT_MS", "3000")),
        },
    }
}
DEFAULT_AUTO_FIELD = "django_mongodb_backend.fields.ObjectIdAutoField"

# --- Internacionalización ----------------------------------------------------
LANGUAGE_CODE = "es-es"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

# --- JWT ---------------------------------------------------------------------
# Clave pública de Auth. En una variable, el PEM puede ir en una sola línea con "\n".
JWT_PUBLIC_KEY = os.environ.get("JWT_PUBLIC_KEY", "").replace("\\n", "\n").strip()
JWT_JWKS_URL = os.environ.get("JWT_JWKS_URL", "").strip()  # Solo se usa si JWT_PUBLIC_KEY está vacía.
if IS_PROD and not (JWT_PUBLIC_KEY or JWT_JWKS_URL):
    raise ImproperlyConfigured("JWT_PUBLIC_KEY o JWT_JWKS_URL es obligatoria con ENV=prod")

# `Bearer dummy-<userId>`, para trabajar sin Auth. Una lista cerrada: con un ENV mal escrito, se rechaza.
ALLOW_DUMMY_TOKEN = ENV in ("local", "ci")

# --- Open Library -------------------------------------------------------------
# Con aplicación y contacto permite 3 peticiones por segundo; vacía, 1. Ver docs/open-library.md.
OPENLIBRARY_USER_AGENT = os.environ.get("CATALOGUE_OPENLIBRARY_USER_AGENT", "").strip()

# --- API ---------------------------------------------------------------------
API_PREFIX = "api/v1/catalogue/"

REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": ["djangorestframework_camel_case.render.CamelCaseJSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["djangorestframework_camel_case.parser.CamelCaseJSONParser"],
    "DEFAULT_AUTHENTICATION_CLASSES": ["catalogue.authentication.BearerAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "UNAUTHENTICATED_USER": None,
    "UNAUTHENTICATED_TOKEN": None,
    "EXCEPTION_HANDLER": "catalogue.errors.exception_handler",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}

SPECTACULAR_SETTINGS = {
    "TITLE": "bUkS · Catálogo",
    "DESCRIPTION": "Micro de Catálogo (G1). Catálogo global de libros y sus ediciones.",
    "VERSION": "0.1.0",
    "OAS_VERSION": "3.1.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "SCHEMA_PATH_PREFIX": r"/api/v1/catalogue",
    "COMPONENT_SPLIT_REQUEST": True,
    "POSTPROCESSING_HOOKS": [
        "drf_spectacular.contrib.djangorestframework_camel_case.camelize_serializer_fields",
        "drf_spectacular.hooks.postprocess_schema_enums",
    ],
}

# --- Logs --------------------------------------------------------------------
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": os.environ.get("LOG_LEVEL", "INFO")},
}
