"""Índices y reglas de `books` que Django no sabe crear en MongoDB (docs/adrs/ADR-001)."""
from django.db import migrations

ISBN_INDEX = "books_editions_isbn13_uniq"
TEXT_INDEX = "books_text"

# El índice único impide que un ISBN esté en dos libros, pero no que se repita dentro del mismo.
# De eso se encarga esta regla, que además exige que haya al menos una edición.
EDITIONS = {"$ifNull": ["$editions", []]}
VALIDATOR = {"$expr": {"$and": [
    {"$gt": [{"$size": EDITIONS}, 0]},
    {"$eq": [{"$size": EDITIONS},
             {"$size": {"$setUnion": [{"$ifNull": ["$editions.isbn13", []]}, []]}}]},
]}}


def create(apps, schema_editor):
    database = schema_editor.connection.database
    database.command("collMod", "books", validator=VALIDATOR)
    database["books"].create_index("editions.isbn13", name=ISBN_INDEX, unique=True)
    database["books"].create_index(
        [("title", "text"), ("authors.name", "text")],
        name=TEXT_INDEX,
        weights={"title": 3, "authors.name": 1},
        # Sin reglas de un idioma concreto: hay títulos en varios.
        default_language="none",
        # Por defecto Mongo usa el campo `language` de cada edición como idioma del índice, y falla
        # si es nulo o no lo conoce. Se apunta a un campo que no existe.
        language_override="_text_language",
    )


def remove(apps, schema_editor):
    database = schema_editor.connection.database
    database["books"].drop_index(TEXT_INDEX)
    database["books"].drop_index(ISBN_INDEX)
    database.command("collMod", "books", validator={})


class Migration(migrations.Migration):
    dependencies = [("catalogue", "0001_initial")]
    operations = [migrations.RunPython(create, remove)]
