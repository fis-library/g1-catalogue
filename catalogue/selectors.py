import unicodedata

from bson import ObjectId
from django.db import connection
from pymongo.collation import Collation

from .models import Book

FIELDS_NOT_IN_LISTS = ("editions", "synopsis")
BY_TITLE = {"title": 1, "_id": 1}
SPANISH_ORDER = Collation(locale="es")
BY_RELEVANCE = {"score": {"$meta": "textScore"}, "_id": 1}
UNICODE_LETTER, UNICODE_MARK, UNICODE_NUMBER = "L", "M", "N"
CATEGORIES_MONGODB_KEEPS_IN_WORDS = (UNICODE_LETTER, UNICODE_MARK, UNICODE_NUMBER)
ZERO_WIDTH_JOINERS = "\u200c\u200d"
SYMBOLS_MONGODB_KEEPS_IN_WORDS = "·€" + ZERO_WIDTH_JOINERS


def get_book(book_id):
    return Book.objects.filter(pk=book_id).first()


def get_existing_books_in_order(ids):
    found = Book.objects.defer(*FIELDS_NOT_IN_LISTS).in_bulk(ids)
    return [found[key] for key in map(ObjectId, ids) if key in found]


def search_books(q=None, *, limit, offset):
    if q is None:
        return _all_in_spanish_order(limit, offset)
    words = _split_words_like_mongodb(q)
    if not words:
        return [], 0
    return _page(_contains_all(words), BY_RELEVANCE, limit, offset)


def _all_in_spanish_order(limit, offset):
    collection = connection.get_collection(Book._meta.db_table)
    only_ids = collection.find({}, {"_id": 1})
    page = only_ids.collation(SPANISH_ORDER).sort(BY_TITLE).skip(offset).limit(limit)
    return get_existing_books_in_order([book["_id"] for book in page]), collection.count_documents({})


def _split_words_like_mongodb(text):
    normalized = unicodedata.normalize("NFC", text)
    spaced = "".join(char if _mongodb_keeps_in_word(char) else " " for char in normalized)
    return [word for word in spaced.split() if _has_letters_or_numbers(word)]


def _mongodb_keeps_in_word(char):
    main_category = unicodedata.category(char)[0]
    return main_category in CATEGORIES_MONGODB_KEEPS_IN_WORDS or char in SYMBOLS_MONGODB_KEEPS_IN_WORDS


def _has_letters_or_numbers(word):
    return any(char.isalnum() for char in word)


def _contains_all(words):
    every_word_required = " ".join(f'"{word}"' for word in words)
    return {"$text": {"$search": every_word_required}}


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
