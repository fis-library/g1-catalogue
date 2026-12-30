"""El micro levantado de verdad, por HTTP y con MongoDB. BASE_URL cambia la dirección."""
import json
import os
from urllib.request import urlopen

import pytest

pytestmark = pytest.mark.e2e

API = os.environ.get("BASE_URL", "http://localhost:8000") + "/api/v1/catalogue"


@pytest.mark.parametrize("path", ["health", "ready"])
def test_responde_ok(path):
    with urlopen(f"{API}/{path}", timeout=5) as res:
        assert res.status == 200
        assert json.load(res) == {"status": "ok"}
