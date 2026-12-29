"""Lo que garantiza la base de datos aunque no se use services.py."""
import pytest
from bson import ObjectId
from django.core.management import call_command
from django.db import DatabaseError, IntegrityError, connection
from pymongo.errors import DuplicateKeyError, PyMongoError, WriteError

from catalogue.models import Author, AuthorRef, Book

from .factories import CATEDRA, HARPER, SOMBRA, make_book, make_edition

pytestmark = [pytest.mark.mongo, pytest.mark.django_db]


def books():
    return connection.database["books"]


def search(text):
    return {b["title"] for b in books().find({"$text": {"$search": text}})}


def test_isbn_repetido_en_otro_libro():
    make_book().save()
    with pytest.raises(IntegrityError):
        make_book(title="Otro").save()
    assert Book.objects.count() == 1


def test_isbn_repetido_dentro_del_mismo_libro():
    with pytest.raises((DatabaseError, PyMongoError)):
        make_book(make_edition(), make_edition()).save()
    assert Book.objects.count() == 0


def test_escribir_directamente_en_mongo_tampoco_repite():
    book, other = make_book(), make_book(make_edition(SOMBRA, title="La sombra del viento"))
    book.save()
    other.save()
    with pytest.raises(WriteError):
        books().update_one({"_id": book.pk}, {"$push": {"editions": {"isbn13": CATEDRA}}})
    with pytest.raises(DuplicateKeyError):
        books().update_one({"_id": book.pk}, {"$push": {"editions": {"isbn13": SOMBRA}}})


def test_un_libro_no_se_queda_sin_ediciones():
    book = make_book()
    book.save()
    with pytest.raises(WriteError):
        books().update_one({"_id": book.pk}, {"$set": {"editions": []}})


def test_el_id_de_open_library_es_unico_pero_puede_faltar():
    Author.objects.create(name="A")
    Author.objects.create(name="B")
    Author.objects.create(name="C", open_library_id="OL1A")
    with pytest.raises(IntegrityError):
        Author.objects.create(name="D", open_library_id="OL1A")


def test_buscar_por_isbn_usa_el_indice():
    plan = books().find({"editions.isbn13": CATEDRA}).explain()["queryPlanner"]["winningPlan"]
    assert "books_editions_isbn13_uniq" in str(plan)


def test_indice_de_texto():
    make_book(authors=[AuthorRef(author_id=ObjectId(), name="Gabriel García Márquez")]).save()
    make_book(make_edition(HARPER, title="La sombra del viento")).save()
    assert search("anos") == search("AÑOS") == {"Cien años de soledad"}
    assert search("sombra") == {"La sombra del viento"}
    assert search("garcia") == {"Cien años de soledad"}  # también por autor
    assert search("quijote") == set()


def test_un_libro_se_encuentra_por_el_titulo_de_cualquier_edicion():
    make_book(make_edition(), make_edition(HARPER, title="One Hundred Years of Solitude", language="en")).save()
    assert search("solitude") == search("soledad") == {"Cien años de soledad"}


@pytest.mark.parametrize("language", ["ca", "ja", None])
def test_el_idioma_de_la_edicion_no_afecta_al_indice_de_texto(language):
    make_book(make_edition(language=language)).save()
    assert search("soledad") == {"Cien años de soledad"}


@pytest.mark.django_db(transaction=True)
def test_la_migracion_de_indices_se_puede_deshacer():
    try:
        call_command("migrate", "catalogue", "0001", verbosity=0)
        assert set(books().index_information()) == {"_id_", "books_open_library_id_5e28cbfa_uniq"}
        make_book(make_edition(), make_edition()).save()  # ya no hay regla que lo impida
        books().delete_many({})
    finally:
        call_command("migrate", "catalogue", verbosity=0)
    assert {"books_text", "books_editions_isbn13_uniq"} <= set(books().index_information())


@pytest.mark.django_db(transaction=True)
def test_la_migracion_del_indice_de_texto_se_recupera_de_un_corte():
    try:
        call_command("migrate", "catalogue", "0002", verbosity=0)
        books().drop_index("books_text")  # como si se hubiera parado entre borrar el índice y crearlo
    finally:
        call_command("migrate", "catalogue", verbosity=0)
    assert "editions.title" in books().index_information()["books_text"]["weights"]


def test_solo_se_crean_las_colecciones_del_modelo():
    assert set(connection.database.list_collection_names()) == {"authors", "books", "genres", "django_migrations"}
