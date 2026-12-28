"""Altas en el catálogo. Todo lo que añada libros o ediciones pasa por aquí (docs/adrs/ADR-001).

Cada alta es una sola escritura sobre un documento: se guarda entera o no se guarda.
"""
from typing import NamedTuple

from bson import ObjectId
from django.db import IntegrityError, connection
from pymongo.errors import DuplicateKeyError

from .isbn import to_isbn10, to_isbn13
from .models import AuthorRef, Book, Edition


class AddResult(NamedTuple):
    created: str  # "book", "edition" o "none", como `created` en el contrato.
    book_id: ObjectId
    edition: Edition


def find_edition(isbn):
    """(libro, edición) de un ISBN-10 o ISBN-13, o None. Lanza InvalidIsbn si no es válido."""
    isbn13 = to_isbn13(isbn)
    book = Book.objects.filter(editions__isbn13=isbn13).first()
    if book is None:
        return None
    return book, next(e for e in book.editions if e.isbn13 == isbn13)


def create_book(*, edition, authors=(), genres=(), synopsis=None, first_published_year=None,
                open_library_id=None):
    """Crea un libro con su primera edición, que será la principal: de ella salen el título y la portada.

    Quien da de alta elige cuál es: en español si la hay; si no, en inglés; si no, cualquiera. El título no
    cambia aunque después entren otras ediciones, porque otros micros pueden haberlo copiado.

    `first_published_year` es el año de la primera publicación de la obra. Si no se conoce, vale el de su
    primera edición con fecha. Una vez guardado no cambia.

    `authors` son instancias de Author ya guardadas y `genres`, ids de Genre. Si el ISBN ya está en el
    catálogo no crea nada. Si ya existe un libro con ese `open_library_id`, le añade la edición.
    """
    prepare_edition(edition)
    book = Book(
        title=edition.title,
        authors=[AuthorRef(author_id=a.pk, name=a.name) for a in authors],
        genres=list(genres),
        synopsis=synopsis,
        open_library_id=open_library_id,
        editions=[edition],
        main_edition=edition.isbn13,
        cover_url=edition.cover_url,
        first_published_year=first_published_year or edition.published_year,
        edition_count=1,
    )
    # La unicidad la comprueba la base de datos al guardar, que es lo único fiable si hay altas a la vez.
    book.full_clean(validate_unique=False)
    try:
        book.save(force_insert=True)
    except IntegrityError:
        if existing := _already_there(edition.isbn13):
            return existing
        same_work = open_library_id and Book.objects.filter(open_library_id=open_library_id).first()
        if not same_work:
            raise
        return add_edition(same_work.pk, edition)
    return AddResult("book", book.pk, edition)


def add_edition(book_id, edition):
    """Añade una edición a un libro y actualiza su número de ediciones, y su año si no tenía.

    Si el ISBN ya está en el catálogo, en este libro o en otro, no cambia nada. Lanza Book.DoesNotExist
    si no hay ningún libro con ese id.
    """
    prepare_edition(edition)
    document = Book._meta.get_field("editions").get_db_prep_save([edition], connection)[0]
    try:
        result = connection.get_collection(Book._meta.db_table).update_one(
            {"_id": ObjectId(book_id), "editions.isbn13": {"$ne": edition.isbn13}},
            [
                {"$set": {"editions": {"$concatArrays": ["$editions", [{"$literal": document}]]}}},
                {"$set": {
                    "edition_count": {"$size": "$editions"},
                    "first_published_year": {"$ifNull": ["$first_published_year", edition.published_year]},
                }},
            ],
        )
    except DuplicateKeyError:
        return _already_there(edition.isbn13)
    if result.matched_count:
        return AddResult("edition", ObjectId(book_id), edition)
    if existing := _already_there(edition.isbn13):
        return existing
    raise Book.DoesNotExist(f"No hay ningún libro con id {book_id}")


def prepare_edition(edition):
    """Normaliza la edición y la valida. Lanza InvalidIsbn o ValidationError.

    Acepta cualquier forma del ISBN en `isbn13`, o solo `isbn10`, y rellena los dos.
    """
    edition.title = edition.title.strip()
    edition.isbn13 = to_isbn13(edition.isbn13 or edition.isbn10)
    edition.isbn10 = to_isbn10(edition.isbn13)
    edition.full_clean()


def _already_there(isbn13):
    found = find_edition(isbn13)
    return found and AddResult("none", found[0].pk, found[1])
