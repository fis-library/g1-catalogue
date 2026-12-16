import pytest


@pytest.mark.parametrize("path", ["/books", "/books/new", "/genres", "/saved-searches", "/editions/9788437604947"])
def test_rutas_de_negocio_piden_token(anon, api, path):
    res = anon.get(f"{api}{path}")
    assert res.status_code == 401
    assert res.json()["code"] == "UNAUTHORIZED"
    assert res["WWW-Authenticate"] == "Bearer"


def test_token_dummy_aceptado(client, api):
    res = client.get(f"{api}/saved-searches")
    assert res.status_code == 200
    assert res.json() == {"items": [], "total": 0, "limit": 20, "offset": 0, "usage": {"used": 0, "limit": 0}}


@pytest.mark.parametrize("header", ["Bearer abc", "Bearer dummy-", "Basic dummy-u-1"])
def test_token_no_valido_401(anon, api, header):
    res = anon.get(f"{api}/genres", HTTP_AUTHORIZATION=header)
    assert res.status_code == 401
    assert res.json()["code"] == "UNAUTHORIZED"
