CIEN_ANOS = "6750b1b2c3d4e5f6b0000001"
SOMBRA = "6750b1b2c3d4e5f6b0000003"


def test_busqueda_paginada(client, api):
    res = client.get(f"{api}/books", {"limit": 2, "offset": 0})
    assert res.status_code == 200
    body = res.json()
    assert set(body) == {"items", "total", "limit", "offset"}
    assert body["total"] == 3
    assert body["limit"] == 2 and body["offset"] == 0
    assert len(body["items"]) == 2

    second = client.get(f"{api}/books", {"limit": 2, "offset": 2}).json()
    assert len(second["items"]) == 1
    assert {b["id"] for b in body["items"]}.isdisjoint({b["id"] for b in second["items"]})


def test_busqueda_devuelve_tarjetas_en_camel_case(client, api):
    body = client.get(f"{api}/books", {"q": "sombra"}).json()
    assert body["total"] == 1
    item = body["items"][0]
    assert item["id"] == SOMBRA
    assert set(item) == {"id", "title", "authors", "genres", "firstPublishedYear", "coverUrl", "editionCount"}


def test_busqueda_por_titulo_sin_tildes(client, api):
    items = client.get(f"{api}/books", {"q": "anos de soledad"}).json()["items"]
    assert [b["id"] for b in items] == [CIEN_ANOS]


def test_busqueda_con_parametros_no_validos(client, api):
    res = client.get(f"{api}/books", {"limit": 0, "offset": -1})
    assert res.status_code == 400
    body = res.json()
    assert body["code"] == "INVALID_PARAMETER"
    assert {"limit", "offset"} <= set(body["details"])


def test_ficha_con_ediciones(client, api):
    res = client.get(f"{api}/books/{CIEN_ANOS}")
    assert res.status_code == 200
    book = res.json()
    assert book["edition"]["isbn13"] == book["mainEdition"] == "9788437604947"
    assert len(book["editions"]) == book["editionCount"] == 2
    dates = [e["publishedDate"] for e in book["editions"]]
    assert dates == sorted(dates, reverse=True)
    assert book["firstPublishedYear"] == 1967
    assert book["title"] == "Cien años de soledad"
    assert [e["title"] for e in book["editions"]] == ["Cien años de soledad", "One Hundred Years of Solitude"]


def test_ficha_con_datos_que_faltan(client, api):
    book = client.get(f"{api}/books/{SOMBRA}").json()
    assert book["synopsis"] is None


def test_ficha_inexistente_404(client, api):
    res = client.get(f"{api}/books/000000000000000000000000")
    assert res.status_code == 404
    assert res.json()["code"] == "BOOK_NOT_FOUND"


def test_ficha_condensada(client, api):
    res = client.get(f"{api}/books/{CIEN_ANOS}", {"view": "summary"})
    assert res.json() == {
        "id": CIEN_ANOS,
        "title": "Cien años de soledad",
        "authors": ["Gabriel García Márquez"],
        "mainGenre": "novela",
        "firstPublishedYear": 1967,
        "coverUrl": "https://covers.openlibrary.org/b/isbn/9788437604947-L.jpg",
    }


def test_ids_devuelve_solo_los_que_existen_en_el_orden_pedido(client, api):
    missing = "0" * 24
    res = client.get(f"{api}/books", {"ids": f"{SOMBRA},{missing},{CIEN_ANOS}", "view": "summary", "limit": 1})
    assert res.status_code == 200
    body = res.json()
    assert [b["id"] for b in body["items"]] == [SOMBRA, CIEN_ANOS]
    assert body["total"] == 2
    assert body["limit"] == 50 and body["offset"] == 0  # ignora limit y offset
    assert "mainGenre" in body["items"][0]


def test_ids_sin_view_devuelve_tarjetas(client, api):
    item = client.get(f"{api}/books", {"ids": CIEN_ANOS}).json()["items"][0]
    assert item["editionCount"] == 2


def test_ids_mal_formados_400(client, api):
    res = client.get(f"{api}/books", {"ids": "b-123"})
    assert res.status_code == 400
    assert res.json()["code"] == "INVALID_PARAMETER"


def test_ids_como_mucho_50(client, api):
    ids = ",".join(f"{i:024x}" for i in range(51))
    res = client.get(f"{api}/books", {"ids": ids})
    assert res.status_code == 400
    assert res.json()["code"] == "TOO_MANY_IDS"


def test_ids_no_se_combina_con_q(client, api):
    res = client.get(f"{api}/books", {"ids": CIEN_ANOS, "q": "soledad"})
    assert res.status_code == 400
    assert res.json()["code"] == "INVALID_FILTER"
