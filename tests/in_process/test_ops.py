from unittest import mock


def test_health_ok_sin_tocar_mongo(anon, api):
    with mock.patch("catalogue.views.mongo_ping", side_effect=AssertionError("health no debe tocar Mongo")):
        res = anon.get(f"{api}/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}


def test_ready_ok_si_mongo_responde(anon, api):
    with mock.patch("catalogue.views.mongo_ping", return_value=None):
        res = anon.get(f"{api}/ready")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}


def test_ready_503_si_mongo_falla(anon, api):
    with mock.patch("catalogue.views.mongo_ping", side_effect=ConnectionError("down")):
        res = anon.get(f"{api}/ready")
    assert res.status_code == 503
    body = res.json()
    assert body["code"] == "NOT_READY"
    assert "message" in body


def test_openapi_y_docs_son_publicos(anon, api):
    res = anon.get(f"{api}/openapi.json")
    assert res.status_code == 200
    paths = res.json()["paths"]
    assert f"{api}/books" in paths
    assert f"{api}/books/{{bookId}}" in paths
    assert f"{api}/editions/{{isbn}}" in paths
    assert anon.get(f"{api}/docs").status_code == 200


def test_ruta_inexistente_usa_formato_de_error(client, api):
    res = client.get(f"{api}/no-existe")
    assert res.status_code == 404
    assert res.json()["code"] == "NOT_FOUND"
