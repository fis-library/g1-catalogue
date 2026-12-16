CIEN_ANOS = "6750b1b2c3d4e5f6b0000001"
SOMBRA = "6750b1b2c3d4e5f6b0000003"
GGM = "6750a1b2c3d4e5f6a0000001"


def test_busqueda_paginada(client, api):
    res = client.get(f"{api}/books", {"limit": 3, "offset": 0})
    assert res.status_code == 200
    body = res.json()
    assert set(body) == {"items", "total", "limit", "offset"}
    assert body["limit"] == 3 and body["offset"] == 0
    assert len(body["items"]) == 3
    assert body["total"] == 10

    second = client.get(f"{api}/books", {"limit": 3, "offset": 3}).json()
    assert {b["id"] for b in body["items"]}.isdisjoint({b["id"] for b in second["items"]})


def test_busqueda_devuelve_tarjetas_en_camel_case(client, api):
    item = client.get(f"{api}/books", {"q": "sombra"}).json()["items"][0]
    assert item["id"] == SOMBRA
    assert set(item) == {"id", "title", "authors", "genres", "firstPublishedYear", "coverUrl", "editionCount"}


def test_busqueda_por_texto_sin_tildes_autor_e_isbn(client, api):
    assert client.get(f"{api}/books", {"q": "anos de soledad"}).json()["items"][0]["id"] == CIEN_ANOS
    by_isbn = client.get(f"{api}/books", {"q": "978-84-376-0494-7"}).json()["items"]
    assert [b["id"] for b in by_isbn] == [CIEN_ANOS]
    by_author = client.get(f"{api}/books", {"author": GGM, "limit": 3}).json()
    assert by_author["total"] == 2


def test_busqueda_con_parametros_no_validos(client, api):
    res = client.get(f"{api}/books", {"limit": 0, "sort": "rating"})
    assert res.status_code == 400
    body = res.json()
    assert body["code"] == "INVALID_PARAMETER"
    assert {"limit", "sort"} <= set(body["details"])


def test_ficha_con_ediciones(client, api):
    res = client.get(f"{api}/books/{CIEN_ANOS}")
    assert res.status_code == 200
    book = res.json()
    assert book["edition"]["isbn13"] == book["mainEdition"] == "9788437604947"
    assert len(book["editions"]) == book["editionCount"] == 4
    assert book["editions"][0]["source"] == "seed"
    dates = [e["publishedDate"] for e in book["editions"]]
    assert dates == sorted(dates, reverse=True)
    assert book["firstPublishedYear"] == 1967


def test_ficha_con_edition_elegida_por_isbn10(client, api):
    book = client.get(f"{api}/books/{CIEN_ANOS}", {"edition": "84-204-0000-9"}).json()
    assert book["edition"]["isbn13"] == "9788420400006"


def test_ficha_inexistente_404(client, api):
    res = client.get(f"{api}/books/000000000000000000000000")
    assert res.status_code == 404
    assert res.json()["code"] == "BOOK_NOT_FOUND"


def test_ficha_con_edicion_de_otro_libro_404(client, api):
    res = client.get(f"{api}/books/{SOMBRA}", {"edition": "9788437604947"})
    assert res.status_code == 404
    assert res.json()["code"] == "EDITION_NOT_FOUND"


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
    assert item["editionCount"] == 4


def test_ids_como_mucho_50(client, api):
    ids = ",".join(f"{i:024x}" for i in range(51))
    res = client.get(f"{api}/books", {"ids": ids})
    assert res.status_code == 400
    assert res.json()["code"] == "TOO_MANY_IDS"


def test_ids_no_se_combina_con_filtros(client, api):
    res = client.get(f"{api}/books", {"ids": CIEN_ANOS, "q": "soledad"})
    assert res.status_code == 400
    assert res.json()["code"] == "INVALID_FILTER"


def test_novedades(client, api):
    body = client.get(f"{api}/books/new").json()
    assert body["total"] == 2


def test_edicion_por_isbn(client, api):
    res = client.get(f"{api}/editions/0-06-088328-6")
    assert res.status_code == 200
    assert res.json()["bookId"] == CIEN_ANOS
    assert res.json()["isbn10"] == "0060883286"
    assert res.json()["isbn13"] == "9780060883287"


def test_edicion_por_isbn_inexistente_o_invalido(client, api):
    missing = client.get(f"{api}/editions/9780000000002")
    assert missing.status_code == 404 and missing.json()["code"] == "EDITION_NOT_FOUND"
    bad = client.get(f"{api}/editions/1234")
    assert bad.status_code == 400 and bad.json()["code"] == "INVALID_ISBN"


def test_generos_y_autores(client, api):
    genres = client.get(f"{api}/genres").json()
    assert {"id": "novela", "name": "Novela"} in genres["items"]
    authors = client.get(f"{api}/authors", {"q": "garcia"}).json()
    assert [a["name"] for a in authors["items"]] == ["Gabriel García Márquez"]
    assert client.get(f"{api}/authors", {"q": "g"}).status_code == 400


def test_ediciones_paginadas_y_ordenadas(client, api):
    newest = client.get(f"{api}/books/{CIEN_ANOS}/editions", {"limit": 2}).json()
    oldest = client.get(f"{api}/books/{CIEN_ANOS}/editions", {"limit": 2, "sort": "publishedDate"}).json()
    assert newest["total"] == 4 and len(newest["items"]) == 2
    assert newest["items"][0]["publishedDate"] >= newest["items"][1]["publishedDate"]
    assert oldest["items"][0]["publishedDate"] == "1967"
