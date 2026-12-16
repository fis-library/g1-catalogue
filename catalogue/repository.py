"""Fuente de datos de los stubs: un JSON fijo (catalogue/data/books.json).

En C2/C3 se sustituye por MongoDB manteniendo esta misma interfaz, para que
las vistas no cambien. Devuelve dicts en snake_case; el renderer los pasa a camelCase.
"""
import json
import unicodedata
from functools import lru_cache
from pathlib import Path

DATA_FILE = Path(__file__).resolve().parent / "data" / "books.json"


def normalize(text):
    """Minúsculas y sin tildes, para comparar textos."""
    text = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in text if not unicodedata.combining(c)).lower().strip()


def _year(edition):
    date = edition.get("published_date") or ""
    return int(date[:4]) if date[:4].isdigit() else None


class StubCatalogue:
    def __init__(self, data):
        self._genres = data["genres"]
        self._authors = data["authors"]
        self._books = {book["id"]: book for book in data["books"]}

    # --- Libros ---------------------------------------------------------------
    def get_book(self, book_id):
        return self._books.get(book_id)

    def get_books(self, ids):
        return [self._books[i] for i in ids if i in self._books]

    def search(self, q=None, genre=None, author=None, language=None, year_from=None,
               year_to=None, sort="relevance", only_last_update=False):
        nq = normalize(q)
        isbn_q = "".join(c for c in (q or "") if c.isalnum()).upper()
        results = []
        for book in self._books.values():
            if only_last_update and not book.get("in_last_update"):
                continue
            if genre and genre not in book["genres"]:
                continue
            if author and author not in {a["id"] for a in book["authors"]}:
                continue
            if language and language not in {e["language"] for e in book["editions"]}:
                continue
            year = first_published_year(book)
            if year_from is not None and (year is None or year < year_from):
                continue
            if year_to is not None and (year is None or year > year_to):
                continue
            score = 1
            if nq:
                score = 0
                if nq in normalize(book["title"]):
                    score = 3
                elif any(nq in normalize(a["name"]) for a in book["authors"]):
                    score = 2
                elif isbn_q and any(isbn_q in (e["isbn13"], e.get("isbn10")) for e in book["editions"]):
                    score = 2
                if not score:
                    continue
            results.append((score, book))

        field, reverse = sort.lstrip("-"), sort.startswith("-")
        if field == "title":
            results.sort(key=lambda r: normalize(r[1]["title"]), reverse=reverse)
        elif field == "firstPublishedYear":
            results.sort(key=lambda r: first_published_year(r[1]) or 0, reverse=reverse)
        else:  # relevance (sin q, todos puntúan igual): más puntuación primero; empate por título.
            results.sort(key=lambda r: (-r[0], normalize(r[1]["title"])))
        return [book for _, book in results]

    # --- Ediciones ------------------------------------------------------------
    def find_edition(self, isbn13):
        for book in self._books.values():
            for edition in book["editions"]:
                if edition["isbn13"] == isbn13:
                    return book, edition
        return None, None

    # --- Filtros --------------------------------------------------------------
    def genres(self):
        return list(self._genres)

    def authors(self, q=None):
        nq = normalize(q)
        found = [a for a in self._authors if nq in normalize(a["name"])]
        return sorted(found, key=lambda a: normalize(a["name"]))


@lru_cache(maxsize=1)
def get_catalogue():
    with DATA_FILE.open(encoding="utf-8") as fh:
        return StubCatalogue(json.load(fh))


# --- Vistas de un libro (dicts listos para serializar) -------------------------
def first_published_year(book):
    years = [y for y in map(_year, book["editions"]) if y is not None]
    return min(years) if years else None


def editions_newest_first(book):
    return sorted(book["editions"], key=lambda e: e.get("published_date") or "", reverse=True)


def main_edition(book):
    return next(e for e in book["editions"] if e["isbn13"] == book["main_edition"])


def book_card(book):
    return {
        "id": book["id"],
        "title": book["title"],
        "authors": book["authors"],
        "genres": book["genres"],
        "first_published_year": first_published_year(book),
        "cover_url": main_edition(book)["cover_url"],
        "edition_count": len(book["editions"]),
    }


def book_summary(book):
    return {
        "id": book["id"],
        "title": book["title"],
        "authors": [a["name"] for a in book["authors"]],
        "main_genre": book["genres"][0] if book["genres"] else None,
        "first_published_year": first_published_year(book),
        "cover_url": main_edition(book)["cover_url"],
    }


def book_detail(book, edition, max_editions=20):
    editions = editions_newest_first(book)
    return {
        "id": book["id"],
        "title": book["title"],
        "authors": book["authors"],
        "genres": book["genres"],
        "synopsis": book["synopsis"],
        "cover_url": main_edition(book)["cover_url"],
        "first_published_year": first_published_year(book),
        "main_edition": book["main_edition"],
        "isbns": [e["isbn13"] for e in editions],
        "edition": edition,
        "editions": editions[:max_editions],
        "edition_count": len(editions),
    }
