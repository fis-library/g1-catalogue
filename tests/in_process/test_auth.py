import pytest


@pytest.mark.parametrize("path", ["/books", "/books/" + "0" * 24])
def test_rutas_de_negocio_piden_token(anon, api, path):
    res = anon.get(f"{api}{path}")
    assert res.status_code == 401
    assert res.json()["code"] == "UNAUTHORIZED"
    assert res["WWW-Authenticate"] == "Bearer"


def test_rutas_publicas_no_miran_el_token(anon, api):
    assert anon.get(f"{api}/health").status_code == 200
    assert anon.get(f"{api}/health", HTTP_AUTHORIZATION="Bearer abc").status_code == 200


@pytest.mark.mongo
@pytest.mark.django_db
def test_token_dummy_aceptado(client, api):
    assert client.get(f"{api}/books").status_code == 200


@pytest.mark.parametrize("header", ["Bearer", "Bearer abc", "Bearer dummy-", "Basic dummy-u-1"])
def test_token_no_valido_401(anon, api, header):
    res = anon.get(f"{api}/books", HTTP_AUTHORIZATION=header)
    assert res.status_code == 401
    assert res.json()["code"] == "UNAUTHORIZED"
