"""Comando seed_catalogue. Los casos de fallo parten de un JSON pequeño y válido que cada test estropea."""
import json
from io import StringIO

import pytest
from django.core.management import CommandError, call_command
from django.db import connection

from catalogue import services
from catalogue.management.commands import seed_catalogue
from catalogue.models import Author, Book, Genre
from catalogue.services import create_book

from .factories import CATEDRA, HARPER, SOMBRA, isbns, make_edition

pytestmark = [pytest.mark.mongo, pytest.mark.django_db]


@pytest.fixture
def data():
    return {
        "genres": [{"id": "novela", "name": "Novela"}, {"id": "misterio", "name": "Misterio"}],
        "authors": [
            {"open_library_id": "OL1A", "name": "Gabriel García Márquez"},
            {"open_library_id": "OL2A", "name": "Carlos Ruiz Zafón"},
        ],
        "books": [
            {
                "open_library_id": "OL1W", "authors": ["OL1A"], "genres": ["novela"], "synopsis": "Macondo.",
                "first_published_year": 1967,
                "editions": [
                    {"isbn13": CATEDRA, "title": "Cien años de soledad", "language": "es", "pages": 496},
                    {"isbn13": HARPER, "title": "One Hundred Years of Solitude", "published_date": "1998"},
                ],
            },
            {
                "open_library_id": "OL2W", "authors": ["OL2A"], "genres": ["misterio", "novela"],
                "editions": [{"isbn13": SOMBRA, "title": "La sombra del viento"}],
            },
        ],
    }


@pytest.fixture
def seed(tmp_path):
    """Ejecuta el comando con esos datos (o con un texto tal cual) y devuelve (salida, avisos)."""
    def run(content):
        path = tmp_path / "books.json"
        path.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")
        out, err = StringIO(), StringIO()
        run.err = err  # Para poder mirar los avisos aunque el comando termine con error.
        call_command("seed_catalogue", file=path, stdout=out, stderr=err)
        return out.getvalue(), err.getvalue()
    return run


def snapshot():
    """Los documentos tal como están en MongoDB."""
    return [list(connection.database[name].find().sort("_id")) for name in ("genres", "authors", "books")]


def assert_empty():
    assert snapshot() == [[], [], []]


def titles():
    return set(Book.objects.values_list("title", flat=True))


def test_carga_generos_autores_y_libros(seed, data):
    assert seed(data) == ("Libros nuevos: 2. Ediciones nuevas: 3.\n", "")
    assert set(Genre.objects.values_list("id", "name")) == {("novela", "Novela"), ("misterio", "Misterio")}
    book = Book.objects.get(open_library_id="OL1W")
    author = Author.objects.get(open_library_id="OL1A")
    assert (book.title, book.main_edition, book.synopsis) == ("Cien años de soledad", CATEDRA, "Macondo.")
    assert (book.genres, book.edition_count, book.first_published_year) == (["novela"], 2, 1967)
    assert [(a.author_id, a.name) for a in book.authors] == [(author.pk, "Gabriel García Márquez")]
    assert [(e.title, e.source, e.pages) for e in book.editions] == [
        ("Cien años de soledad", "seed", 496), ("One Hundred Years of Solitude", "seed", None)]


def test_repetirlo_no_cambia_nada(seed, data):
    seed(data)
    before = snapshot()
    assert seed(data) == ("Libros nuevos: 0. Ediciones nuevas: 0.\n", "")
    assert snapshot() == before


def test_tras_un_corte_completa_lo_que_falta(seed, data, monkeypatch):
    def cut(*args):
        raise ConnectionError("corte")

    monkeypatch.setattr(seed_catalogue, "add_edition", cut)
    with pytest.raises(ConnectionError):
        seed(data)
    assert Book.objects.get().edition_count == 1  # el primer libro, sin su segunda edición

    monkeypatch.setattr(seed_catalogue, "add_edition", services.add_edition)
    assert seed(data)[0] == "Libros nuevos: 1. Ediciones nuevas: 2.\n"
    assert Book.objects.get(open_library_id="OL1W").edition_count == 2


def test_isbn_repetido_en_el_mismo_libro_entra_una_vez(seed, data):
    data["books"][0]["editions"].append({"isbn13": "84-376-0494-X", "title": "Repetida"})
    assert seed(data) == ("Libros nuevos: 2. Ediciones nuevas: 3.\n", "")


@pytest.mark.parametrize("main", [True, False])
def test_un_isbn_de_otro_libro_no_mezcla_las_ediciones(seed, data, main):
    """Tanto si es la edición principal (se omite el libro) como otra (se omite solo esa edición)."""
    other = create_book(edition=make_edition(CATEDRA if main else HARPER, title="Otro")).book_id
    _, err = seed(data)
    assert "ya está en otro libro" in err
    assert Book.objects.get(pk=other).edition_count == 1
    if main:
        assert titles() == {"Otro", "La sombra del viento"}
    else:
        assert Book.objects.get(open_library_id="OL1W").edition_count == 1


@pytest.mark.parametrize("fields", [
    {"isbn13": "9788437604948"}, {"isbn13": None}, {"title": " "}, {"title": None}, {"published_date": "ayer"},
    {"language": "spa"}, {"pages": 0}, {"cover_url": "portada.jpg"}, {"chapters": 20},
])
def test_un_libro_no_valido_no_se_guarda_ni_frena_a_los_demas(seed, data, fields):
    data["books"][0]["editions"][1].update(fields)  # la primera edición es válida: el libro no se queda a medias
    with pytest.raises(CommandError, match="Libros con errores: 1"):
        seed(data)
    assert "No se ha cargado OL1W" in seed.err.getvalue()
    assert titles() == {"La sombra del viento"}


def test_un_ano_original_no_valido(seed, data):
    data["books"][0]["first_published_year"] = "hace mucho"
    with pytest.raises(CommandError):
        seed(data)
    assert titles() == {"La sombra del viento"}


def test_una_edicion_sin_titulo_se_avisa(seed, data):
    del data["books"][0]["editions"][0]["title"]
    with pytest.raises(CommandError):
        seed(data)
    assert titles() == {"La sombra del viento"}


@pytest.mark.parametrize("fields, message", [
    ({"genres": ["novela", "inventado"]}, "géneros que no existen: inventado"),
    ({"authors": ["OL9A"]}, "autores que no existen: OL9A"),
    ({"open_library_id": None}, "sin `open_library_id`"),
    ({"editions": []}, "no tiene ediciones"),
    ({"editions": ["9788408131724"]}, "lista de objetos"),
])
def test_con_referencias_rotas_no_escribe_nada(seed, data, fields, message):
    data["books"][1].update(fields)
    with pytest.raises(CommandError, match=message):
        seed(data)
    assert_empty()


@pytest.mark.parametrize("content", ["", "{", "[]", "{}", '{"genres": [], "authors": [], "books": [{}]}'])
def test_un_json_mal_formado_no_escribe_nada(seed, content):
    with pytest.raises(CommandError):
        seed(content)
    assert_empty()


def test_un_fichero_que_no_existe(tmp_path):
    with pytest.raises(CommandError, match="No se puede leer"):
        call_command("seed_catalogue", file=tmp_path / "nada.json")


def test_un_libro_con_muchas_ediciones(seed, data):
    data["books"][0]["editions"] = [{"isbn13": isbn, "title": "Cien años"} for isbn in isbns(30)]
    seed(data)
    assert Book.objects.get(open_library_id="OL1W").edition_count == 30


def test_el_json_del_repo_se_carga_entero():
    data = json.loads(seed_catalogue.DEFAULT_FILE.read_text(encoding="utf-8"))
    err = StringIO()
    call_command("seed_catalogue", stdout=StringIO(), stderr=err)
    assert err.getvalue() == ""
    assert Book.objects.count() == len(data["books"])
    assert sum(Book.objects.values_list("edition_count", flat=True)) == sum(len(b["editions"]) for b in data["books"])
