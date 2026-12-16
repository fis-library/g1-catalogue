"""Normalización de ISBN: acepta ISBN-10 o ISBN-13, con o sin guiones, y devuelve el ISBN-13."""
import re


def _isbn13_check(stem12):
    total = sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(stem12))
    return str((10 - total % 10) % 10)


def _isbn10_valid(isbn):
    total = sum((10 - i) * (10 if c == "X" else int(c)) for i, c in enumerate(isbn))
    return total % 11 == 0


def to_isbn13(raw):
    """Devuelve el ISBN-13 o None si `raw` no es un ISBN válido."""
    isbn = re.sub(r"[\s-]", "", raw or "").upper()
    if re.fullmatch(r"\d{9}[\dX]", isbn):
        if not _isbn10_valid(isbn):
            return None
        stem = "978" + isbn[:9]
        return stem + _isbn13_check(stem)
    if re.fullmatch(r"97[89]\d{10}", isbn):
        return isbn if _isbn13_check(isbn[:12]) == isbn[12] else None
    return None
