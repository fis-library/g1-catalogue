"""Datos fijos de los stubs de C1, sin MongoDB. Se borra cuando C5 y C6 hagan las consultas reales.

Los ids ya tienen forma de ObjectId para que otros micros puedan guardarlos.
"""
import unicodedata

GGM = {"id": "6750a1b2c3d4e5f6a0000001", "name": "Gabriel García Márquez"}
ZAFON = {"id": "6750a1b2c3d4e5f6a0000002", "name": "Carlos Ruiz Zafón"}
ORWELL = {"id": "6750a1b2c3d4e5f6a0000004", "name": "George Orwell"}


def _edition(isbn13, isbn10, title, publisher, published_date, pages, language, added_at,
             edition_name=None):
    return {
        "isbn13": isbn13,
        "isbn10": isbn10,
        "title": title,
        "publisher": publisher,
        "edition_name": edition_name,
        "published_date": published_date,
        "language": language,
        "pages": pages,
        "cover_url": f"https://covers.openlibrary.org/b/isbn/{isbn13}-L.jpg",
        "source": "seed",
        "added_at": added_at,
    }


BOOKS = [
    {
        "id": "6750b1b2c3d4e5f6b0000001",
        "title": "Cien años de soledad",
        "authors": [GGM],
        "genres": ["novela", "realismo-magico", "clasicos"],
        "synopsis": "La historia de la familia Buendía a lo largo de siete generaciones en el pueblo de Macondo.",
        "main_edition": "9788437604947",
        "editions": [
            _edition(isbn13="9788437604947", isbn10="843760494X", title="Cien años de soledad",
                     publisher="Cátedra",
                     edition_name="Letras Hispánicas", published_date="2007", pages=496,
                     language="es", added_at="2026-11-12T10:00:00Z"),
            _edition(isbn13="9780060883287", isbn10="0060883286", title="One Hundred Years of Solitude",
                     publisher="Harper Perennial",
                     edition_name="Modern Classics", published_date="1967", pages=417,
                     language="en", added_at="2026-11-14T09:00:00Z"),
        ],
    },
    {
        "id": "6750b1b2c3d4e5f6b0000003",
        "title": "La sombra del viento",
        "authors": [ZAFON],
        "genres": ["novela", "misterio"],
        "synopsis": None,  # Estado «faltan datos» de la ficha.
        "main_edition": "9788408131724",
        "editions": [
            _edition(isbn13="9788408131724", isbn10="8408131729", title="La sombra del viento",
                     publisher="Planeta",
                     published_date="2001", pages=576, language="es", added_at="2026-11-15T10:00:00Z"),
        ],
    },
    {
        "id": "6750b1b2c3d4e5f6b0000005",
        "title": "1984",
        "authors": [ORWELL],
        "genres": ["ciencia-ficcion", "distopia", "clasicos"],
        "synopsis": "Winston Smith trabaja para el Partido en un estado vigilado por el Gran Hermano.",
        "main_edition": "9780451524935",
        "editions": [
            _edition(isbn13="9780451524935", isbn10="0451524934", title="1984",
                     publisher="Signet Classics",
                     published_date="1949", pages=328, language="en",
                     added_at="2026-11-17T10:00:00Z"),
        ],
    },
]

_BY_ID = {book["id"]: book for book in BOOKS}


def _normalize(text):
    text = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in text if not unicodedata.combining(c)).lower().strip()


def get_book(book_id):
    return _BY_ID.get(book_id)


def get_books(ids):
    """Los que existen, en el orden pedido."""
    return [_BY_ID[i] for i in ids if i in _BY_ID]


def search(q=None):
    """Stub: `q` solo filtra por título. Los filtros y el orden reales son de C5."""
    nq = _normalize(q)
    return [book for book in BOOKS if nq in _normalize(book["title"])]


def _main_edition(book):
    return next(e for e in book["editions"] if e["isbn13"] == book["main_edition"])


def _first_published_year(book):
    return min(int(e["published_date"][:4]) for e in book["editions"])


def _newest_first(book):
    return sorted(book["editions"], key=lambda e: e["published_date"], reverse=True)


def book_card(book):
    return {
        "id": book["id"],
        "title": book["title"],
        "authors": book["authors"],
        "genres": book["genres"],
        "first_published_year": _first_published_year(book),
        "cover_url": _main_edition(book)["cover_url"],
        "edition_count": len(book["editions"]),
    }


def book_summary(book):
    return {
        "id": book["id"],
        "title": book["title"],
        "authors": [a["name"] for a in book["authors"]],
        "main_genre": book["genres"][0] if book["genres"] else None,
        "first_published_year": _first_published_year(book),
        "cover_url": _main_edition(book)["cover_url"],
    }


def book_detail(book):
    editions = _newest_first(book)
    return {
        "id": book["id"],
        "title": book["title"],
        "authors": book["authors"],
        "genres": book["genres"],
        "synopsis": book["synopsis"],
        "cover_url": _main_edition(book)["cover_url"],
        "first_published_year": _first_published_year(book),
        "main_edition": book["main_edition"],
        "isbns": [e["isbn13"] for e in editions],
        "edition": _main_edition(book),
        "editions": editions,
        "edition_count": len(editions),
    }
