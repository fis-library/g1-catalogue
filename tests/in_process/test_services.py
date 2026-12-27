from concurrent.futures import ThreadPoolExecutor

import pytest
from bson import ObjectId
from django.core.exceptions import ValidationError
from django.db import connection

from catalogue.isbn import InvalidIsbn
from catalogue.models import Author, Book
from catalogue.services import add_edition, create_book, find_edition

from .factories import CATEDRA, HARPER, SOMBRA, isbns, make_edition

pytestmark = [pytest.mark.mongo, pytest.mark.django_db]


def cien_anos(**fields):
    return create_book(**{"edition": make_edition(published_date="2007"), **fields})


def test_crear_libro():
    author = Author.objects.create(name="Gabriel García Márquez")
    result = create_book(
        authors=[author], genres=["novela", "clasicos"],
        edition=make_edition(title=" Cien años de soledad ", published_date="2007-05", cover_url="https://example.com/a.jpg", pages=496),
    )
    assert result.created == "book"
    book = Book.objects.get(pk=result.book_id)
    assert book.title == "Cien años de soledad"
    assert [(a.author_id, a.name) for a in book.authors] == [(author.pk, "Gabriel García Márquez")]
    assert book.genres == ["novela", "clasicos"]
    assert book.main_edition == CATEDRA
    assert (book.cover_url, book.first_published_year, book.edition_count) == ("https://example.com/a.jpg", 2007, 1)
    assert (book.editions[0].isbn10, book.editions[0].pages) == ("843760494X", 496)


def test_anadir_edicion_actualiza_el_libro():
    book_id = cien_anos().book_id
    result = add_edition(book_id, make_edition(HARPER, title="One Hundred Years of Solitude",
                                               published_date="1967", language="en"))
    assert (result.created, result.book_id) == ("edition", book_id)
    book = Book.objects.get(pk=book_id)
    assert [e.isbn13 for e in book.editions] == [CATEDRA, HARPER]
    assert (book.edition_count, book.first_published_year, book.main_edition) == (2, 2007, CATEDRA)
    assert book.editions[1].added_at.tzinfo is not None
    assert (book.title, book.editions[1].title) == ("Cien años de soledad", "One Hundred Years of Solitude")


def test_el_ano_ignora_las_ediciones_sin_fecha():
    book_id = cien_anos(edition=make_edition()).book_id
    assert Book.objects.get(pk=book_id).first_published_year is None
    add_edition(book_id, make_edition(HARPER, published_date="1967"))
    add_edition(book_id, make_edition(SOMBRA))
    assert Book.objects.get(pk=book_id).first_published_year == 1967


@pytest.mark.parametrize("isbn", ["9788437604947", "978-84-376-0494-7", "84-376-0494-X"])
def test_un_isbn_que_ya_esta_no_crea_nada(isbn):
    book_id = cien_anos().book_id
    other_id = create_book(edition=make_edition(SOMBRA, title="La sombra del viento")).book_id
    for result in (
        create_book(edition=make_edition(isbn, title="Otro")),
        add_edition(book_id, make_edition(isbn)),
        add_edition(other_id, make_edition(isbn)),
    ):
        assert (result.created, result.book_id, result.edition.isbn13) == ("none", book_id, CATEDRA)
    assert sorted(Book.objects.values_list("edition_count", flat=True)) == [1, 1]


def test_edicion_solo_con_isbn10():
    result = cien_anos(edition=make_edition(isbn13="", isbn10="843760494X"))
    assert (result.edition.isbn13, result.edition.isbn10) == (CATEDRA, "843760494X")


def test_misma_obra_de_open_library_anade_la_edicion():
    book_id = cien_anos(open_library_id="OL274505W").book_id
    result = cien_anos(open_library_id="OL274505W", edition=make_edition(HARPER))
    assert (result.created, result.book_id) == ("edition", book_id)
    assert Book.objects.get().edition_count == 2


def test_datos_no_validos_no_guardan_nada():
    with pytest.raises(InvalidIsbn):
        cien_anos(edition=make_edition("9788437604948"))
    with pytest.raises(ValidationError):
        cien_anos(edition=make_edition(title="  "))
    with pytest.raises(ValidationError):
        cien_anos(edition=make_edition(pages=-1))
    assert Book.objects.count() == 0

    book_id = cien_anos().book_id
    with pytest.raises(ValidationError):
        add_edition(book_id, make_edition(HARPER, published_date="ayer"))
    assert Book.objects.get(pk=book_id).edition_count == 1


@pytest.mark.parametrize("original, edition, expected", [
    (1967, "2007", 1967), (1967, None, 1967), (None, "2007", 2007), (2010, "2007", 2010),
])
def test_el_ano_del_libro_es_el_original(original, edition, expected):
    book_id = cien_anos(first_published_year=original, edition=make_edition(published_date=edition)).book_id
    assert Book.objects.get(pk=book_id).first_published_year == expected
    add_edition(book_id, make_edition(HARPER, published_date="1990"))
    book = Book.objects.get(pk=book_id)
    assert (book.first_published_year, book.editions[1].published_year) == (expected, 1990)


def test_un_texto_con_dolar_se_guarda_tal_cual():
    book_id = cien_anos().book_id
    add_edition(book_id, make_edition(HARPER, publisher="$title"))
    assert Book.objects.get(pk=book_id).editions[1].publisher == "$title"


def test_anadir_a_un_libro_que_no_existe():
    with pytest.raises(Book.DoesNotExist):
        add_edition(ObjectId(), make_edition())


def test_buscar_una_edicion():
    book_id = cien_anos().book_id
    add_edition(book_id, make_edition(HARPER))
    book, edition = find_edition("0-06-088328-6")
    assert (book.pk, edition.isbn13) == (book_id, HARPER)
    assert find_edition(SOMBRA) is None


def in_parallel(function, items):
    def run(item):
        try:
            return function(item)
        finally:
            connection.close()

    with ThreadPoolExecutor(max_workers=16) as pool:
        return [r.created for r in pool.map(run, items)]


@pytest.mark.django_db(transaction=True)
def test_altas_a_la_vez_sobre_el_mismo_libro():
    book_id = cien_anos().book_id
    new = isbns(30)
    created = in_parallel(lambda isbn: add_edition(book_id, make_edition(isbn)), new * 2)
    assert (created.count("edition"), created.count("none")) == (30, 30)
    book = Book.objects.get(pk=book_id)
    assert book.edition_count == 31
    assert sorted(e.isbn13 for e in book.editions) == sorted([CATEDRA, *new])


@pytest.mark.django_db(transaction=True)
def test_el_mismo_libro_creado_a_la_vez_solo_entra_una_vez():
    created = in_parallel(lambda _: cien_anos(), range(16))
    assert (created.count("book"), created.count("none")) == (1, 15)
    assert Book.objects.count() == 1
