import os

import pytest
from django.conf import settings
from pymongo import MongoClient
from pymongo.errors import PyMongoError
from rest_framework.test import APIClient

API = "/api/v1/catalogue"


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


@pytest.fixture
def anon():
    """Cliente sin token."""
    return APIClient()


@pytest.fixture
def client():
    """Cliente con el token de transición `Bearer dummy-<userId>`."""
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION="Bearer dummy-u-123")
    return c


@pytest.fixture
def api():
    return API
