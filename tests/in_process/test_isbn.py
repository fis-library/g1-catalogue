import pytest

from catalogue.isbn import InvalidIsbn, to_isbn10, to_isbn13


@pytest.mark.parametrize("raw", [
    "9788437604947", "978-84-376-0494-7", "843760494X", "84-376-0494-x", " 84 376 0494 X ",
])
def test_cualquier_forma_da_el_mismo_isbn13(raw):
    assert to_isbn13(raw) == "9788437604947"


def test_isbn13_con_prefijo_979():
    assert to_isbn13("979-10-90636-07-1") == "9791090636071"


@pytest.mark.parametrize("raw", [
    None, "", "abc",
    "9788437604948",  # dígito de control incorrecto
    "8437604940",
    "978843760494",  # le falta un dígito
    "97884376049470",
    "9771234567898",  # 13 dígitos que no son un ISBN
    "٩٧٨٨٤٣٧٦٠٤٩٤٧",  # dígitos que no son ASCII
])
def test_isbn_no_valido(raw):
    with pytest.raises(InvalidIsbn):
        to_isbn13(raw)


@pytest.mark.parametrize("isbn13, isbn10", [
    ("9788437604947", "843760494X"), ("9780060883287", "0060883286"), ("9791090636071", None),
])
def test_isbn10_equivalente(isbn13, isbn10):
    assert to_isbn10(isbn13) == isbn10
