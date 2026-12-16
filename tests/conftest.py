import pytest
from rest_framework.test import APIClient

API = "/api/v1/catalogue"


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
