"""Modelo del catálogo. Las ediciones van embebidas en su libro (docs/adrs/ADR-001).

Para dar de alta libros o ediciones hay que usar `services.py`: valida los datos y añade las ediciones sin
pisar las que entren a la vez. `Book.save()` no hace ninguna de las dos cosas.
"""
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models
from django.utils import timezone
from django_mongodb_backend.fields import (
    ArrayField,
    EmbeddedModelArrayField,
    ObjectIdField,
)
from django_mongodb_backend.managers import MongoManager
from django_mongodb_backend.models import EmbeddedModel

from .isbn import InvalidIsbn, to_isbn13


def validate_isbn13(value):
    try:
        normalized = to_isbn13(value)
    except InvalidIsbn as exc:
        raise ValidationError(str(exc), code="invalid_isbn") from exc
    if normalized != value:
        raise ValidationError("El ISBN tiene que estar normalizado a ISBN-13.", code="isbn_not_normalized")


def open_library_id_field():
    """Id en Open Library, para reconocer lo que ya se importó. Es único, pero puede faltar."""
    return models.CharField(max_length=20, null=True, blank=True, unique=True)


class Author(models.Model):
    name = models.CharField(max_length=300)
    open_library_id = open_library_id_field()

    class Meta:
        db_table = "authors"

    def __str__(self):
        return self.name


class Genre(models.Model):
    id = models.SlugField(primary_key=True, max_length=60)
    name = models.CharField(max_length=100)

    class Meta:
        db_table = "genres"

    def __str__(self):
        return self.name


class AuthorRef(EmbeddedModel):
    """Autor dentro de un libro: su id y una copia del nombre, para no consultar `authors` en cada tarjeta."""

    author_id = ObjectIdField()
    name = models.CharField(max_length=300)

    class Meta:
        managed = False  # Va dentro de Book: sin esto, la migración crearía una colección vacía.

    def __str__(self):
        return self.name


class Edition(EmbeddedModel):
    class Source(models.TextChoices):
        OPEN_LIBRARY = "openlibrary"
        SEED = "seed"

    isbn13 = models.CharField(max_length=13, validators=[validate_isbn13])
    title = models.CharField(max_length=500, help_text="El de esta edición, en su idioma")
    isbn10 = models.CharField(max_length=10, null=True, blank=True)
    publisher = models.CharField(max_length=300, null=True, blank=True)
    edition_name = models.CharField(max_length=300, null=True, blank=True)
    published_date = models.CharField(
        max_length=10, null=True, blank=True, help_text="YYYY, YYYY-MM o YYYY-MM-DD",
        validators=[RegexValidator(r"^[0-9]{4}(-(0[1-9]|1[0-2])(-(0[1-9]|[12][0-9]|3[01]))?)?\Z")],
    )
    language = models.CharField(
        max_length=2, null=True, blank=True, help_text="ISO 639-1",
        validators=[RegexValidator(r"^[a-z]{2}\Z")],
    )
    pages = models.IntegerField(null=True, blank=True, validators=[MinValueValidator(1)])
    cover_url = models.URLField(max_length=500, null=True, blank=True)
    source = models.CharField(max_length=20, choices=Source.choices)
    # Sin índice único: aquí `unique=True` se ignoraría. La edición ya se identifica por su ISBN.
    open_library_id = models.CharField(max_length=20, null=True, blank=True)
    added_at = models.DateTimeField(default=timezone.now)

    class Meta:
        managed = False  # Va dentro de Book: sin esto, la migración crearía una colección vacía.

    def __str__(self):
        return self.isbn13

    @property
    def published_year(self):
        return int(self.published_date[:4]) if self.published_date else None


class Book(models.Model):
    title = models.CharField(max_length=500)  # El de la edición principal.
    authors = EmbeddedModelArrayField(AuthorRef, default=list, blank=True)
    genres = ArrayField(models.SlugField(max_length=60), default=list, blank=True,
                        help_text="Ids de Genre; el primero es el principal")
    synopsis = models.TextField(null=True, blank=True)
    open_library_id = open_library_id_field()
    editions = EmbeddedModelArrayField(Edition)
    main_edition = models.CharField(max_length=13, help_text="ISBN-13 de la primera edición que entró")

    # Los mantiene services.py.
    cover_url = models.URLField(max_length=500, null=True, blank=True, help_text="La de la edición principal")
    # El de la obra original; si no se conoce, el de su primera edición con fecha.
    first_published_year = models.IntegerField(null=True, blank=True)
    edition_count = models.PositiveIntegerField()

    objects = MongoManager()

    class Meta:
        db_table = "books"

    def __str__(self):
        return self.title

    @property
    def author_names(self):
        return [author.name for author in self.authors]

    @property
    def main_genre(self):
        return self.genres[0] if self.genres else None

    @property
    def main_edition_data(self):
        return next(e for e in self.editions if e.isbn13 == self.main_edition)

    @property
    def editions_newest_first(self):
        undated_last = ""
        return sorted(self.editions, key=lambda e: e.published_date or undated_last, reverse=True)

    @property
    def isbns(self):
        return [edition.isbn13 for edition in self.editions_newest_first]

    def clean(self):
        """El backend no ejecuta los validadores de los modelos embebidos, así que se hace aquí."""
        for field in ("authors", "editions"):
            for item in getattr(self, field):
                try:
                    item.full_clean()
                except ValidationError as exc:
                    raise ValidationError({field: exc.messages}) from exc
