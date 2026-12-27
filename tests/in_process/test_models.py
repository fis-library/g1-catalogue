"""Validación de los modelos, sin MongoDB."""
import pytest
from bson import ObjectId
from django.core.exceptions import ValidationError

from catalogue.models import AuthorRef

from .factories import make_book, make_edition


def validate(book):
    book.full_clean(validate_unique=False)


def test_libro_valido():
    validate(make_book(
        make_edition(isbn10="843760494X", published_date="2007-05", language="es", pages=496,
                     cover_url="https://covers.openlibrary.org/b/isbn/9788437604947-L.jpg"),
        authors=[AuthorRef(author_id=ObjectId(), name="Gabriel García Márquez")], genres=["realismo-magico"],
    ))


def test_los_datos_opcionales_pueden_faltar():
    validate(make_book())


@pytest.mark.parametrize("fields", [
    {"isbn13": "9788437604948"},
    {"isbn13": "843760494X"},  # válido, pero sin normalizar
    {"published_date": "05/2007"},
    {"published_date": "2007-13"},
    {"published_date": "2007\n"},
    {"title": ""},
    {"title": "a" * 501},
    {"language": "spa"},
    {"language": "ES"},
    {"pages": 0},
    {"pages": -5},
    {"cover_url": "javascript:alert(1)"},
    {"source": "otra"},
])
def test_edicion_no_valida(fields):
    with pytest.raises(ValidationError) as exc:
        validate(make_book(make_edition(**fields), title="Cien años de soledad"))
    assert set(exc.value.message_dict) == {"editions"}


@pytest.mark.parametrize("fields", [
    {"title": ""}, {"editions": []}, {"genres": ["Realismo mágico"]},
    {"authors": [AuthorRef(author_id=ObjectId(), name="")]},
])
def test_libro_no_valido(fields):
    with pytest.raises(ValidationError) as exc:
        validate(make_book(**fields))
    assert set(exc.value.message_dict) == set(fields)
