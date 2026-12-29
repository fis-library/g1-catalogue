"""Lecturas de libros. Las altas están en services.py."""
import re
import unicodedata

from bson import ObjectId
from django.db import connection

from .models import Book

FIELDS_NOT_IN_LISTS = ("editions", "synopsis")
BY_TITLE = {"title": 1, "_id": 1}
BY_RELEVANCE = {"score": {"$meta": "textScore"}, "_id": 1}


def get_book(book_id):
    return Book.objects.filter(pk=book_id).first()


def get_books(ids):
    """Los que existen, en el orden pedido."""
    found = Book.objects.defer(*FIELDS_NOT_IN_LISTS).in_bulk(ids)
    return [found[key] for key in map(ObjectId, ids) if key in found]


def search_books(q=None, *, limit, offset):
    """Devuelve (libros de la página, total)."""
    if q is None:
        return _page({}, BY_TITLE, limit, offset)
    words = _split_words(q)
    if not words:
        return [], 0
    return _page(_contains_all(words), BY_RELEVANCE, limit, offset)


def _split_words(text):
    return re.findall(r"[^\W_]+", unicodedata.normalize("NFC", text))


def _contains_all(words):
    quoted_words = " ".join(f'"{word}"' for word in words)  # Sin comillas, MongoDB se conforma con una.
    return {"$text": {"$search": quoted_words}}


def _page(match, order, limit, offset):
    books = Book.objects.raw_aggregate([
        {"$match": match},
        {"$sort": order},
        {"$skip": offset},
        {"$limit": limit},
        {"$project": dict.fromkeys(FIELDS_NOT_IN_LISTS, 0)},
    ])
    total = connection.get_collection(Book._meta.db_table).count_documents(match)
    return list(books), total
