import re

import pytest
from bson import ObjectId
from django.db import connection
from django.test.utils import CaptureQueriesContext

from catalogue.models import Author
from catalogue.serializers import MAX_OFFSET

from .factories import CATEDRA, HARPER, SOMBRA, isbns, make_edition, save_book

MISSING = "0" * 24


@pytest.fixture
def cien_anos():
    return save_book(
        make_edition(CATEDRA, published_date="2007", language="es", publisher="Cátedra",
                     cover_url="https://example.com/catedra.jpg"),
        make_edition(HARPER, title="One Hundred Years of Solitude", published_date="1970", language="en"),
        authors=["Gabriel García Márquez"], genres=["novela", "clasicos"], first_published_year=1967,
        synopsis="La historia de los Buendía.",
    )


@pytest.fixture
def sombra():
    """Un libro con todo lo opcional vacío."""
    return save_book(make_edition(SOMBRA, title="La sombra del viento"))


def ids_of(response):
    assert response.status_code == 200, response.content
    return [item["id"] for item in response.json()["items"]]


# --- Listado y paginación -------------------------------------------------------


@pytest.mark.mongo
@pytest.mark.django_db
def test_sin_libros_la_lista_esta_vacia(client, api):
    assert client.get(f"{api}/books").json() == {"items": [], "total": 0, "limit": 20, "offset": 0}


@pytest.mark.mongo
@pytest.mark.django_db
def test_tarjeta(client, api, cien_anos):
    author = Author.objects.get()
    assert client.get(f"{api}/books").json()["items"] == [{
        "id": str(cien_anos.pk),
        "title": "Cien años de soledad",
        "authors": [{"id": str(author.pk), "name": "Gabriel García Márquez"}],
        "genres": ["novela", "clasicos"],
        "firstPublishedYear": 1967,
        "coverUrl": "https://example.com/catedra.jpg",
        "editionCount": 2,
    }]


@pytest.mark.mongo
@pytest.mark.django_db
def test_sin_q_el_orden_es_el_alfabetico_espanol(client, api):
    titles = ["Zorro", "Ñandú", "abeja", "Águila roja", "Nube", "¿Qué pasaría si...?", "Oso", "Barco"]
    for isbn, title in zip(isbns(len(titles)), titles, strict=True):
        save_book(make_edition(isbn, title=title))
    items = client.get(f"{api}/books").json()["items"]
    assert [item["title"] for item in items] == [
        "¿Qué pasaría si...?", "abeja", "Águila roja", "Barco", "Nube", "Ñandú", "Oso", "Zorro",
    ]


@pytest.mark.mongo
@pytest.mark.django_db
def test_las_paginas_van_por_titulo_y_no_repiten_libros(client, api):
    titles = ["Drácula", "Autobiografía", "Hamlet", "Autobiografía", "Autobiografía"]
    books = [save_book(make_edition(isbn, title=title)) for isbn, title in zip(isbns(5), titles, strict=True)]
    expected = [str(b.pk) for b in sorted(books, key=lambda b: (b.title, b.pk))]

    pages = [client.get(f"{api}/books", {"limit": 2, "offset": offset}) for offset in (0, 2, 4)]
    assert [ids_of(page) for page in pages] == [expected[:2], expected[2:4], expected[4:]]
    assert [page.json()["total"] for page in pages] == [5, 5, 5]


@pytest.mark.mongo
@pytest.mark.django_db
@pytest.mark.parametrize("params", [{}, {"q": "libro"}])
def test_las_consultas_no_crecen_con_los_libros(client, api, params):
    for i, isbn in enumerate(isbns(5)):
        save_book(make_edition(isbn, title=f"Libro {i}"))
    with CaptureQueriesContext(connection) as queries:
        assert len(ids_of(client.get(f"{api}/books", params))) == 5
    assert len(queries) <= 3  # Los ids de la página, sus libros y el total.


def test_busqueda_con_parametros_no_validos(client, api):
    res = client.get(f"{api}/books", {"limit": 0, "offset": -1})
    assert res.status_code == 400
    body = res.json()
    assert body["code"] == "INVALID_PARAMETER"
    assert {"limit", "offset"} <= set(body["details"])


def test_offset_demasiado_grande_400(client, api):
    res = client.get(f"{api}/books", {"offset": MAX_OFFSET + 1})
    assert res.status_code == 400
    assert "offset" in res.json()["details"]


@pytest.mark.mongo
@pytest.mark.django_db
@pytest.mark.parametrize("params", [{}, {"q": "soledad"}])
def test_offset_maximo_da_una_pagina_vacia(client, api, cien_anos, params):
    res = client.get(f"{api}/books", {"offset": MAX_OFFSET, "limit": 100, **params})
    assert res.status_code == 200
    assert res.json()["items"] == []
    assert res.json()["total"] == 1


# --- Búsqueda por texto ---------------------------------------------------------


@pytest.mark.mongo
@pytest.mark.django_db
@pytest.mark.parametrize("q", [
    "soledad",
    "SOLEDAD",
    "anos de soledad",          # sin tildes
    "garcia marquez",           # autor
    "soledad marquez",          # título y autor
    "solitude",                 # título de otra edición
    "-soledad", '"soledad', "¿soledad?", "cien-años",  # los signos no son operadores
])
def test_q_encuentra_el_libro(client, api, cien_anos, sombra, q):
    assert ids_of(client.get(f"{api}/books", {"q": q})) == [str(cien_anos.pk)]


@pytest.mark.mongo
@pytest.mark.django_db
@pytest.mark.parametrize("q", [
    "dragones",
    "soledad viento",           # cada palabra está en un libro distinto
    "...",                      # sin ninguna palabra
])
def test_q_sin_resultados(client, api, cien_anos, sombra, q):
    body = client.get(f"{api}/books", {"q": q}).json()
    assert (body["items"], body["total"]) == ([], 0)


@pytest.mark.mongo
@pytest.mark.django_db
def test_q_ordena_por_relevancia_y_pagina(client, api):
    first, second = isbns(2)
    by_author = save_book(make_edition(first, title="1984"), authors=["George Orwell"])
    by_title = save_book(make_edition(second, title="Orwell"))

    assert ids_of(client.get(f"{api}/books", {"q": "orwell"})) == [str(by_title.pk), str(by_author.pk)]
    page = client.get(f"{api}/books", {"q": "orwell", "limit": 1, "offset": 1})
    assert ids_of(page) == [str(by_author.pk)]
    assert page.json()["total"] == 2


# --- Lectura por ids ------------------------------------------------------------


@pytest.mark.mongo
@pytest.mark.django_db
def test_ids_devuelve_solo_los_que_existen_en_el_orden_pedido(client, api, cien_anos, sombra):
    ids = f"{sombra.pk},{MISSING},{cien_anos.pk}"
    res = client.get(f"{api}/books", {"ids": ids, "view": "summary", "limit": 1})
    assert ids_of(res) == [str(sombra.pk), str(cien_anos.pk)]
    body = res.json()
    assert body["total"] == 2
    assert body["limit"] == 50 and body["offset"] == 0  # ignora limit y offset
    assert "mainGenre" in body["items"][0]


@pytest.mark.mongo
@pytest.mark.django_db
def test_ids_sin_view_devuelve_tarjetas(client, api, cien_anos):
    res = client.get(f"{api}/books", {"ids": str(cien_anos.pk)})
    assert ids_of(res) == [str(cien_anos.pk)]
    assert res.json()["items"][0]["editionCount"] == 2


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
    res = client.get(f"{api}/books", {"ids": MISSING, "q": "soledad"})
    assert res.status_code == 400
    assert res.json()["code"] == "INVALID_FILTER"


# --- Ficha ----------------------------------------------------------------------


@pytest.mark.mongo
@pytest.mark.django_db
def test_ficha_con_ediciones(client, api, cien_anos):
    res = client.get(f"{api}/books/{cien_anos.pk}")
    assert res.status_code == 200
    book = res.json()
    assert set(book) == {"id", "title", "authors", "genres", "synopsis", "coverUrl", "firstPublishedYear",
                         "mainEdition", "isbns", "edition", "editions", "editionCount"}
    assert book["id"] == str(cien_anos.pk)
    assert book["authors"] == [{"id": str(Author.objects.get().pk), "name": "Gabriel García Márquez"}]
    assert (book["firstPublishedYear"], book["synopsis"]) == (1967, "La historia de los Buendía.")
    assert book["mainEdition"] == book["edition"]["isbn13"] == CATEDRA
    assert [e["title"] for e in book["editions"]] == ["Cien años de soledad", "One Hundred Years of Solitude"]
    assert book["isbns"] == [CATEDRA, HARPER]
    assert book["editionCount"] == 2

    edition = book["edition"]
    assert re.match(r"\d{4}-\d\d-\d\dT.*Z$", edition.pop("addedAt"))
    assert edition == {
        "isbn13": CATEDRA, "isbn10": "843760494X", "title": "Cien años de soledad", "publisher": "Cátedra",
        "editionName": None, "publishedDate": "2007", "language": "es", "pages": None,
        "coverUrl": "https://example.com/catedra.jpg", "source": "seed",
    }


@pytest.mark.mongo
@pytest.mark.django_db
def test_ficha_con_datos_que_faltan(client, api, sombra):
    res = client.get(f"{api}/books/{sombra.pk}")
    assert res.status_code == 200
    book = res.json()
    assert (book["authors"], book["genres"]) == ([], [])
    assert book["synopsis"] is book["coverUrl"] is book["firstPublishedYear"] is None


@pytest.mark.mongo
@pytest.mark.django_db
def test_ficha_ediciones_de_la_mas_reciente_a_la_mas_antigua(client, api):
    dates = ["1990", None, "2007-05", "2007", None, "2007-05-02"]
    book = save_book(*(make_edition(isbn, published_date=date) for isbn, date in zip(isbns(6), dates, strict=True)))
    res = client.get(f"{api}/books/{book.pk}")
    assert res.status_code == 200
    assert [e["publishedDate"] for e in res.json()["editions"]] == [
        "2007-05-02", "2007-05", "2007", "1990", None, None]


@pytest.mark.mongo
@pytest.mark.django_db
def test_ficha_con_mas_de_20_ediciones(client, api):
    codes = isbns(25)
    # La principal es la primera, que aquí es la más antigua: no está entre las 20 más recientes.
    saved = save_book(*(make_edition(isbn, published_date=str(1990 + i)) for i, isbn in enumerate(codes)))
    res = client.get(f"{api}/books/{saved.pk}")
    assert res.status_code == 200
    book = res.json()
    newest_first = codes[::-1]
    assert [e["isbn13"] for e in book["editions"]] == newest_first[:20]
    assert book["isbns"] == newest_first
    assert book["editionCount"] == 25
    assert book["edition"]["isbn13"] == book["mainEdition"] == codes[0]


@pytest.mark.mongo
@pytest.mark.django_db
def test_ficha_condensada(client, api, cien_anos):
    res = client.get(f"{api}/books/{cien_anos.pk}", {"view": "summary"})
    assert res.status_code == 200
    assert res.json() == {
        "id": str(cien_anos.pk),
        "title": "Cien años de soledad",
        "authors": ["Gabriel García Márquez"],
        "mainGenre": "novela",
        "firstPublishedYear": 1967,
        "coverUrl": "https://example.com/catedra.jpg",
    }


@pytest.mark.mongo
@pytest.mark.django_db
def test_ficha_condensada_sin_genero(client, api, sombra):
    res = client.get(f"{api}/books/{sombra.pk}", {"view": "summary"})
    assert res.status_code == 200
    assert res.json()["mainGenre"] is None


@pytest.mark.mongo
@pytest.mark.django_db
def test_ficha_inexistente_404(client, api):
    res = client.get(f"{api}/books/{ObjectId()}")
    assert res.status_code == 404
    assert res.json()["code"] == "BOOK_NOT_FOUND"


@pytest.mark.parametrize("book_id", ["no-es-id", "123", "Z" * 24])
def test_ficha_con_id_mal_formado_400(client, api, book_id):
    res = client.get(f"{api}/books/{book_id}")
    assert res.status_code == 400
    assert res.json()["code"] == "INVALID_PARAMETER"
