"""ISBN: validación y conversión. En el catálogo, una edición se identifica siempre por su ISBN-13."""
import re


class InvalidIsbn(ValueError):
    """No es un ISBN-10 ni un ISBN-13 válido."""


def _check_digit_13(first12):
    total = sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(first12))
    return str(-total % 10)


def _check_digit_10(first9):
    total = sum(int(d) * (10 - i) for i, d in enumerate(first9))
    digit = -total % 11
    return "X" if digit == 10 else str(digit)


def to_isbn13(raw):
    """Convierte un ISBN-10 o ISBN-13, con o sin guiones, a ISBN-13. Lanza InvalidIsbn si no es válido."""
    isbn = re.sub(r"[\s-]", "", raw or "").upper()
    if re.fullmatch(r"[0-9]{9}[0-9X]", isbn) and isbn[9] == _check_digit_10(isbn[:9]):
        first12 = "978" + isbn[:9]
        return first12 + _check_digit_13(first12)
    if re.fullmatch(r"97[89][0-9]{10}", isbn) and isbn[12] == _check_digit_13(isbn[:12]):
        return isbn
    raise InvalidIsbn(f"ISBN no válido: {raw!r}")


def to_isbn10(isbn13):
    """ISBN-10 equivalente a un ISBN-13 ya normalizado, o None si no tiene (los que empiezan por 979)."""
    if not isbn13.startswith("978"):
        return None
    first9 = isbn13[3:12]
    return first9 + _check_digit_10(first9)
