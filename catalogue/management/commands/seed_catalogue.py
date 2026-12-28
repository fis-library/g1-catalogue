"""Carga inicial del catálogo desde un JSON. No llama a ninguna API ni borra nada; se puede repetir."""
import json
from collections import Counter
from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from catalogue.isbn import InvalidIsbn
from catalogue.models import Author, Book, Edition, Genre
from catalogue.services import add_edition, create_book, prepare_edition

DEFAULT_FILE = Path(__file__).resolve().parents[2] / "seed" / "books.json"


class Command(BaseCommand):
    help = "Carga géneros, autores y libros de un JSON. Si se repite, solo añade lo que falta."

    def add_arguments(self, parser):
        parser.add_argument("--file", type=Path, default=DEFAULT_FILE, help="JSON que se carga (por defecto, %(default)s)")

    def handle(self, *args, **options):
        data = read(options["file"])
        for genre in data["genres"]:
            Genre.objects.get_or_create(id=genre["id"], defaults={"name": genre["name"]})
        authors = {
            author["open_library_id"]: Author.objects.get_or_create(
                open_library_id=author["open_library_id"], defaults={"name": author["name"]})[0]
            for author in data["authors"]
        }

        created, failed = Counter(), 0
        for book in data["books"]:
            try:
                created += self.load_book(book, authors)
            except (InvalidIsbn, ValidationError, TypeError, AttributeError) as exc:
                failed += 1
                reason = "; ".join(exc.messages) if isinstance(exc, ValidationError) else exc
                self.stderr.write(f"No se ha cargado {book['open_library_id']}: {reason}")

        self.stdout.write(f"Libros nuevos: {created['book']}. Ediciones nuevas: {created['edition']}.")
        if failed:
            raise CommandError(f"Libros con errores: {failed}. El resto se ha cargado.")

    def load_book(self, data, authors):
        """Crea el libro, o le añade las ediciones que falten si ya existe. Devuelve cuánto ha creado."""
        editions = [Edition(**{"title": "", **fields, "source": Edition.Source.SEED}) for fields in data["editions"]]
        for edition in editions:  # Antes de guardar nada: un libro no se queda a medias por una edición mala.
            prepare_edition(edition)

        created = Counter()
        work_id = data["open_library_id"]
        book = Book.objects.filter(open_library_id=work_id).first()
        if book is None:
            result = create_book(
                edition=editions[0],
                authors=[authors[key] for key in data["authors"]],
                genres=data["genres"],
                synopsis=data.get("synopsis"),
                first_published_year=data.get("first_published_year"),
                open_library_id=work_id,
            )
            if result.created == "none":  # El ISBN es de otro libro: no se mezclan sus ediciones.
                self.stderr.write(f"Omitido {work_id}: el ISBN {editions[0].isbn13} ya está en otro libro.")
                return created
            created.update(book=1, edition=1)
            book = Book.objects.get(pk=result.book_id)

        present = {edition.isbn13 for edition in book.editions}
        for edition in editions:
            if edition.isbn13 in present:
                continue
            present.add(edition.isbn13)
            if add_edition(book.pk, edition).created == "none":
                self.stderr.write(f"Edición omitida en {work_id}: el ISBN {edition.isbn13} ya está en otro libro.")
            else:
                created["edition"] += 1
        return created


def read(path):
    """Lee el JSON y comprueba su estructura y sus referencias, para no escribir nada si está mal."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise CommandError(f"No se puede leer {path}: {exc}") from exc
    try:
        genres = {genre["id"] for genre in data["genres"] if genre["name"]}
        authors = {author["open_library_id"] for author in data["authors"] if author["name"]}
        problems = []
        for book in data["books"]:
            work_id = book["open_library_id"]
            if not work_id:  # Sin id no se reconoce el libro al repetir la carga, y se mezclaría con otros.
                problems.append("Hay un libro sin `open_library_id`")
            if unknown := set(book["genres"]) - genres:
                problems.append(f"{work_id}: géneros que no existen: {', '.join(sorted(unknown))}")
            if unknown := set(book["authors"]) - authors:
                problems.append(f"{work_id}: autores que no existen: {', '.join(sorted(unknown))}")
            if not isinstance(book["editions"], list) or not all(isinstance(e, dict) for e in book["editions"]):
                problems.append(f"{work_id}: `editions` tiene que ser una lista de objetos")
            elif not book["editions"]:
                problems.append(f"{work_id}: no tiene ediciones")
    except (KeyError, TypeError, AttributeError) as exc:
        raise CommandError(f"El JSON no tiene la estructura esperada: {exc!r}") from exc
    if problems:
        raise CommandError("No se ha cargado nada:\n" + "\n".join(problems))
    return data
