import pytest


@pytest.mark.parametrize("path", ["/books", "/books/" + "0" * 24])
def test_rutas_de_negocio_piden_token(anon, api, path):
    res = anon.get(f"{api}{path}")
    assert res.status_code == 401
    assert res.json()["code"] == "UNAUTHORIZED"
    assert res["WWW-Authenticate"] == "Bearer"


@pytest.mark.mongo
@pytest.mark.django_db
def test_token_dummy_aceptado(client, api):
    assert client.get(f"{api}/books").status_code == 200


@pytest.mark.parametrize("header", ["Bearer abc", "Bearer dummy-", "Basic dummy-u-1"])
def test_token_no_valido_401(anon, api, header):
    res = anon.get(f"{api}/books", HTTP_AUTHORIZATION=header)
    assert res.status_code == 401
    assert res.json()["code"] == "UNAUTHORIZED"
