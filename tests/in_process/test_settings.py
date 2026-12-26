import os
import subprocess
import sys

import pytest
from django.conf import settings


@pytest.mark.parametrize(("db_name", "uri", "expected"), [
    ("buks_otra", "mongodb://localhost:27017/buks_uri", "buks_otra"),
    ("", "mongodb://localhost:27017/buks_uri", "buks_uri"),
    ("", "mongodb://u:p@localhost:27017/?authSource=admin", "buks_catalogue"),
])
def test_nombre_de_la_base(db_name, uri, expected):
    """MONGODB_DB_NAME manda; si falta, la base de la URI; si no, la del micro."""
    # En otro proceso, porque settings.py lee el entorno al importarse.
    res = subprocess.run(
        [sys.executable, "-c", "from config import settings; print(settings.DATABASES['default']['NAME'])"],
        cwd=settings.BASE_DIR, env={**os.environ, "MONGODB_DB_NAME": db_name, "MONGODB_URI": uri},
        capture_output=True, text=True, check=True,
    )
    assert res.stdout.strip() == expected
