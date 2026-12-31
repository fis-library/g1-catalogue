"""Validación del JWT de Auth, con claves creadas aquí: sin Auth y sin red."""
import base64
import io
import json
import logging
import time
from urllib.error import URLError

import jwt
import pytest
from jwt.algorithms import RSAAlgorithm

from catalogue import tokens
from catalogue.authentication import BearerAuthentication
from tests.conftest import USER_ID, new_private_key, public_pem

KID = "clave-de-prueba"
JWKS_URL = "http://auth.test/jwks.json"


def b64(data):
    return base64.urlsafe_b64encode(json.dumps(data).encode()).decode().rstrip("=")


@pytest.fixture
def signed(auth_key):
    """Un token como los de Auth, con los claims, la firma o el `kid` que se cambien."""
    def make(key=None, alg="RS256", kid=KID, drop=None, **changes):
        now = int(time.time())
        claims = {"sub": USER_ID, "username": "ana_lectora", "roles": ["user"],
                  "iss": "buks-auth", "aud": "buks", "iat": now, "exp": now + 900, **changes}
        claims.pop(drop, None)
        return jwt.encode(claims, key or auth_key, algorithm=alg, headers={"kid": kid})
    return make


@pytest.fixture
def status(anon, api):
    """Código de una ruta protegida con ese token. Un libro con el id mal da 400 sin tocar MongoDB."""
    def call(token):
        res = anon.get(f"{api}/books/x", HTTP_AUTHORIZATION=f"Bearer {token}")
        if res.status_code == 401:
            assert res.json()["code"] == "UNAUTHORIZED"
            assert res["WWW-Authenticate"] == "Bearer"
        return res.status_code
    return call


ACCEPTED = 400  # Pasa la autenticación y falla después, por el id del libro.


@pytest.mark.mongo
@pytest.mark.django_db
def test_con_un_jwt_se_leen_los_libros(anon, api, signed):
    assert anon.get(f"{api}/books", HTTP_AUTHORIZATION=f"Bearer {signed()}").status_code == 200


def test_el_usuario_sale_del_token(rf, signed):
    request = rf.get("/", HTTP_AUTHORIZATION=f"Bearer {signed(roles=['admin'])}")
    user, _ = BearerAuthentication().authenticate(request)
    assert (user.id, user.username, user.roles) == (USER_ID, "ana_lectora", ("admin",))


@pytest.mark.parametrize("changes", [
    {"exp": 1},
    {"iss": "otro"},
    {"aud": "otro"},
    *({"drop": claim} for claim in tokens.CLAIMS),
], ids=str)
def test_claims_no_validos_401(status, signed, changes):
    assert status(signed(**changes)) == 401


def test_margen_de_reloj(status, signed):
    now = int(time.time())
    assert status(signed(exp=now - 3)) == ACCEPTED
    assert status(signed(exp=now - 60)) == 401


def test_firma_de_otra_clave_401(status, signed):
    assert status(signed(key=new_private_key())) == 401


def test_roles_cambiados_a_mano_401(status, signed):
    header, payload, signature = signed().split(".")
    claims = jwt.decode(f"{header}.{payload}.{signature}", options={"verify_signature": False})
    assert status(f"{header}.{b64({**claims, 'roles': ['admin']})}.{signature}") == 401


def test_solo_se_acepta_rs256(status, signed):
    assert status(signed(key="x" * 32, alg="HS256")) == 401
    assert status(signed(alg="RS512")) == 401  # Firmado con la clave buena.
    _, payload, _ = signed().split(".")
    assert status(f"{b64({'alg': 'none', 'typ': 'JWT'})}.{payload}.") == 401


def test_dummy_rechazado_en_produccion(status, signed, settings):
    assert status(f"dummy-{USER_ID}") == ACCEPTED
    settings.ALLOW_DUMMY_TOKEN = False
    assert status(f"dummy-{USER_ID}") == 401
    assert status(signed()) == ACCEPTED


# --- De dónde sale la clave ----------------------------------------------------


@pytest.fixture
def jwks(settings, monkeypatch, auth_key):
    """Sin JWT_PUBLIC_KEY y con un JWKS simulado. `response` es lo que devuelve; `calls`, las descargas."""
    class FakeJwks:
        response = {"keys": [{**RSAAlgorithm.to_jwk(auth_key.public_key(), as_dict=True),
                              "kid": KID, "use": "sig", "alg": "RS256"}]}
        calls = 0

    def open_url(opener, request, timeout=None):
        FakeJwks.calls += 1
        if isinstance(FakeJwks.response, Exception):
            raise FakeJwks.response
        body = FakeJwks.response
        return io.BytesIO(body if isinstance(body, bytes) else json.dumps(body).encode())

    settings.JWT_PUBLIC_KEY = ""
    settings.JWT_JWKS_URL = JWKS_URL
    monkeypatch.setattr("urllib.request.OpenerDirector.open", open_url)
    tokens.jwks_client.cache_clear()
    yield FakeJwks
    tokens.jwks_client.cache_clear()


def test_jwks_si_no_hay_clave_y_con_cache(status, signed, jwks):
    assert [status(signed()), status(signed())] == [ACCEPTED, ACCEPTED]
    assert jwks.calls == 1


def test_la_clave_de_la_variable_tiene_prioridad(status, signed, jwks, settings, auth_key):
    settings.JWT_PUBLIC_KEY = public_pem(auth_key)
    assert status(signed()) == ACCEPTED
    assert jwks.calls == 0


def test_jwks_con_otra_firma_o_sin_la_clave_401(status, signed, jwks):
    assert status(signed(key=new_private_key())) == 401
    assert status(signed(kid="otra")) == 401


@pytest.mark.parametrize("response", [URLError("caído"), ConnectionResetError(), b"<html>", [], {"keys": []}], ids=repr)
def test_si_el_jwks_falla_401_y_aviso(status, signed, jwks, caplog, response):
    jwks.response = response
    token = signed()
    with caplog.at_level(logging.WARNING, logger="catalogue"):
        assert status(token) == 401
    assert "JWT_JWKS_URL" in caplog.text
    assert token not in caplog.text


@pytest.mark.parametrize(("key", "url"), [("CAMBIAME", ""), ("", ""), ("", "sin-esquema")])
def test_clave_mal_configurada_401_y_aviso(status, signed, settings, caplog, key, url):
    settings.JWT_PUBLIC_KEY, settings.JWT_JWKS_URL = key, url
    with caplog.at_level(logging.WARNING, logger="catalogue"):
        assert status(signed()) == 401
    assert "No se puede comprobar el token" in caplog.text


def test_un_token_malo_no_avisa_de_la_clave(status, signed, caplog):
    with caplog.at_level(logging.WARNING, logger="catalogue"):
        assert status(signed(exp=1)) == 401
    assert "No se puede comprobar el token" not in caplog.text
