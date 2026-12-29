from catalogue.isbn import _check_digit_13
from catalogue.models import Author, Book, Edition
from catalogue.services import add_edition, create_book

CATEDRA = "9788437604947"
HARPER = "9780060883287"
SOMBRA = "9788408131724"


def make_edition(isbn13=CATEDRA, **fields):
    return Edition(**{"isbn13": isbn13, "title": "Cien años de soledad", "source": "seed", **fields})


def make_book(*editions, **fields):
    """Libro sin guardar y sin pasar por services.py."""
    editions = list(editions) or [make_edition()]
    return Book(**{"title": editions[0].title if editions else "Cien años de soledad", "editions": editions, "main_edition": editions[0].isbn13,
                   "edition_count": len(editions), **fields})


def save_book(main_edition, *other_editions, author_names=(), **fields):
    authors = [Author.objects.create(name=name) for name in author_names]
    book_id = create_book(edition=main_edition, authors=authors, **fields).book_id
    for edition in other_editions:
        add_edition(book_id, edition)
    return Book.objects.get(pk=book_id)


def isbns(count):
    """`count` ISBN-13 válidos y distintos."""
    return [first12 + _check_digit_13(first12) for first12 in (f"978{i:09d}" for i in range(count))]
