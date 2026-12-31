import os

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from django.conf import settings
from pymongo import MongoClient
from pymongo.errors import PyMongoError
from rest_framework.test import APIClient

API = "/api/v1/catalogue"
USER_ID = "675f1a2b3c4d5e6f7a8b9c0d"  # Como los de Auth: un ObjectId.


def mongo_is_up():
    try:
        with MongoClient(settings.MONGODB_URI, serverSelectionTimeoutMS=1000) as mongo:
            mongo.admin.command("ping")
    except PyMongoError:
        return False
    return True


@pytest.hookimpl(trylast=True)  # Después de aplicar `-m`, para no buscar MongoDB si no hace falta.
def pytest_collection_modifyitems(items):
    """Sin MongoDB, los tests con marca `mongo` se saltan; en CI no, para que fallen en vez de no ejecutarse."""
    needs_mongo = [item for item in items if item.get_closest_marker("mongo")]
    if not needs_mongo or os.environ.get("ENV") == "ci" or mongo_is_up():
        return
    for item in needs_mongo:
        item.add_marker(pytest.mark.skip(reason="No hay MongoDB en MONGODB_URI"))


def new_private_key():
    """Una clave nueva, solo en memoria."""
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def public_pem(private_key):
    return private_key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()


@pytest.fixture(scope="session")
def auth_key():
    """Hace de clave privada de Auth."""
    return new_private_key()


@pytest.fixture(autouse=True)
def jwt_settings(settings, auth_key):
    """Los tests no usan ni la clave ni la URL del `.env`: no dependen de Auth ni de la red."""
    settings.JWT_PUBLIC_KEY = public_pem(auth_key)
    settings.JWT_JWKS_URL = ""


@pytest.fixture
def anon():
    """Cliente sin token."""
    return APIClient()


@pytest.fixture
def client():
    """Cliente con el token de transición `Bearer dummy-<userId>`."""
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f"Bearer dummy-{USER_ID}")
    return c


@pytest.fixture
def api():
    return API
