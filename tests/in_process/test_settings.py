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


def load_settings(**env):
    """Importa settings.py en otro proceso y escribe si acepta el token dummy."""
    base = {"DJANGO_SECRET_KEY": "x", "MONGODB_URI": "mongodb://localhost/x", "JWT_PUBLIC_KEY": "", "JWT_JWKS_URL": ""}
    return subprocess.run(
        [sys.executable, "-c", "from config import settings; print(settings.ALLOW_DUMMY_TOKEN)"],
        cwd=settings.BASE_DIR, env={**os.environ, **base, **env}, capture_output=True, text=True, check=False,
    )


@pytest.mark.parametrize(("env", "allowed"), [
    ("local", "True"), ("ci", "True"), ("prod", "False"), ("production", "False"),
])
def test_dummy_solo_en_local_y_ci(env, allowed):
    res = load_settings(ENV=env, JWT_PUBLIC_KEY="x")
    assert res.stdout.strip() == allowed, res.stderr


def test_produccion_no_arranca_sin_clave_ni_jwks():
    res = load_settings(ENV="prod")
    assert res.returncode != 0
    assert "JWT_PUBLIC_KEY o JWT_JWKS_URL es obligatoria" in res.stderr


@pytest.mark.parametrize("name", ["JWT_PUBLIC_KEY", "JWT_JWKS_URL"])
def test_produccion_arranca_con_una_de_las_dos(name):
    assert load_settings(ENV="prod", **{name: "x"}).returncode == 0


def test_clave_publica_en_una_sola_linea():
    res = subprocess.run(
        [sys.executable, "-c", "from config import settings; print(settings.JWT_PUBLIC_KEY)"],
        cwd=settings.BASE_DIR, env={**os.environ, "JWT_PUBLIC_KEY": r"uno\ndos\n"},
        capture_output=True, text=True, check=True,
    )
    assert res.stdout.splitlines() == ["uno", "dos"]


@pytest.mark.parametrize(("value", "expected"), [
    (" bUkS-catalogue (equipo@example.org) ", "bUkS-catalogue (equipo@example.org)"),
    (None, ""),
])
def test_user_agent_de_open_library_es_opcional(value, expected):
    env = {**os.environ, "ENV": "prod", "DJANGO_SECRET_KEY": "x", "MONGODB_URI": "mongodb://localhost/x",
           "JWT_PUBLIC_KEY": "x", "CATALOGUE_OPENLIBRARY_USER_AGENT": value}
    if value is None:
        del env["CATALOGUE_OPENLIBRARY_USER_AGENT"]
    res = subprocess.run(
        [sys.executable, "-c", "from config import settings; print(settings.OPENLIBRARY_USER_AGENT)"],
        cwd=settings.BASE_DIR, env=env, capture_output=True, text=True, check=True,
    )
    assert res.stdout.strip() == expected
