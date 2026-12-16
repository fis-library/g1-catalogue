import pytest
from rest_framework.test import APIClient

API = "/api/v1/catalogue"
USER_ID = "u-123"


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
