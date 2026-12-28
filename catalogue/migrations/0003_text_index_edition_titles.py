"""El índice de texto incluye el título de cada edición: un libro se encuentra por su título en cualquier idioma."""
from django.db import migrations

TEXT_INDEX = "books_text"


def rebuild(schema_editor, weights):
    books = schema_editor.connection.database["books"]
    # MongoDB solo admite un índice de texto por colección, así que hay que borrar el anterior.
    # Puede faltar si una ejecución anterior se cortó justo después de borrarlo.
    if TEXT_INDEX in books.index_information():
        books.drop_index(TEXT_INDEX)
    books.create_index(
        [(field, "text") for field in weights],
        name=TEXT_INDEX,
        weights=weights,
        # Igual que en 0002: sin reglas de un idioma concreto y sin usar el `language` de las ediciones.
        default_language="none",
        language_override="_text_language",
    )


def add_edition_titles(apps, schema_editor):
    rebuild(schema_editor, {"title": 3, "editions.title": 2, "authors.name": 1})


def remove_edition_titles(apps, schema_editor):
    rebuild(schema_editor, {"title": 3, "authors.name": 1})


class Migration(migrations.Migration):
    dependencies = [("catalogue", "0002_book_indexes")]
    operations = [migrations.RunPython(add_edition_titles, remove_edition_titles)]
