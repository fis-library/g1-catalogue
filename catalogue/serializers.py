"""Serializers de los stubs.

Los campos van en snake_case; el renderer y el hook de drf-spectacular los
publican en camelCase. Los parámetros de consulta se llaman ya como en la URL.
"""
from rest_framework import serializers

# --- Comunes -------------------------------------------------------------------


class ErrorSerializer(serializers.Serializer):
    code = serializers.CharField(help_text="Código estable, p. ej. BOOK_NOT_FOUND")
    message = serializers.CharField()
    details = serializers.DictField(required=False)


class PaginationParams(serializers.Serializer):
    limit = serializers.IntegerField(required=False, default=20, min_value=1, max_value=100)
    offset = serializers.IntegerField(required=False, default=0, min_value=0)


def paginated(child_class, name):
    """Sobre de paginación común: {items, total, limit, offset}."""
    return type(name, (serializers.Serializer,), {
        "items": child_class(many=True),
        "total": serializers.IntegerField(),
        "limit": serializers.IntegerField(),
        "offset": serializers.IntegerField(),
    })


class HealthSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=["ok"])


# --- Libros y ediciones -------------------------------------------------------


class AuthorSerializer(serializers.Serializer):
    id = serializers.CharField()
    name = serializers.CharField()


class GenreSerializer(serializers.Serializer):
    id = serializers.CharField(help_text="Slug del género, p. ej. novela-historica")
    name = serializers.CharField()


class EditionSerializer(serializers.Serializer):
    isbn13 = serializers.CharField()
    isbn10 = serializers.CharField(allow_null=True)
    publisher = serializers.CharField(allow_null=True)
    edition_name = serializers.CharField(allow_null=True)
    published_date = serializers.CharField(allow_null=True, help_text="YYYY, YYYY-MM o YYYY-MM-DD, como la da la fuente")
    language = serializers.CharField(allow_null=True, help_text="ISO 639-1")
    pages = serializers.IntegerField(allow_null=True)
    chapters = serializers.IntegerField(allow_null=True)
    cover_url = serializers.URLField(allow_null=True)
    source = serializers.ChoiceField(choices=["openlibrary", "seed"], help_text="De dónde salieron los datos")
    added_at = serializers.DateTimeField()


class EditionLookupSerializer(EditionSerializer):
    book_id = serializers.CharField()


class BookCardSerializer(serializers.Serializer):
    id = serializers.CharField()
    title = serializers.CharField()
    authors = AuthorSerializer(many=True)
    genres = serializers.ListField(child=serializers.CharField())
    first_published_year = serializers.IntegerField(allow_null=True)
    cover_url = serializers.URLField(allow_null=True)
    edition_count = serializers.IntegerField()


class BookSummarySerializer(serializers.Serializer):
    id = serializers.CharField()
    title = serializers.CharField()
    authors = serializers.ListField(child=serializers.CharField())
    main_genre = serializers.CharField(allow_null=True)
    first_published_year = serializers.IntegerField(allow_null=True)
    cover_url = serializers.URLField(allow_null=True)


class BookDetailSerializer(serializers.Serializer):
    id = serializers.CharField()
    title = serializers.CharField()
    authors = AuthorSerializer(many=True)
    genres = serializers.ListField(child=serializers.CharField())
    synopsis = serializers.CharField(allow_null=True)
    cover_url = serializers.URLField(allow_null=True)
    first_published_year = serializers.IntegerField(allow_null=True)
    main_edition = serializers.CharField(help_text="ISBN-13 de la edición principal")
    isbns = serializers.ListField(child=serializers.CharField())
    edition = EditionSerializer(help_text="Edición que se está viendo: la de ?edition= o la principal")
    editions = EditionSerializer(many=True, help_text="De la más reciente a la más antigua (las primeras 20; el resto con /editions)")
    edition_count = serializers.IntegerField()


BookCardPage = paginated(BookCardSerializer, "BookCardPage")
BookSummaryPage = paginated(BookSummarySerializer, "BookSummaryPage")
EditionPage = paginated(EditionSerializer, "EditionPage")
GenrePage = paginated(GenreSerializer, "GenrePage")
AuthorPage = paginated(AuthorSerializer, "AuthorPage")


# --- Parámetros de consulta ---------------------------------------------------

OBJECT_ID = r"^[a-f0-9]{24}$"
SORT_CHOICES = ["relevance", "title", "-title", "firstPublishedYear", "-firstPublishedYear"]
SEARCH_FILTERS = ["q", "genre", "author", "language", "yearFrom", "yearTo"]
MAX_IDS = 50


class BookFilterParams(PaginationParams):
    genre = serializers.CharField(required=False, help_text="Id (slug) del género")
    author = serializers.RegexField(OBJECT_ID, required=False, help_text="Id del autor (de GET /authors)")
    language = serializers.RegexField(r"^[a-z]{2}$", required=False, help_text="Idioma de alguna edición, ISO 639-1")
    yearFrom = serializers.IntegerField(required=False, min_value=0, max_value=2100)
    yearTo = serializers.IntegerField(required=False, min_value=0, max_value=2100)


class BookSearchParams(BookFilterParams):
    ids = serializers.CharField(
        required=False,
        help_text="Hasta 50 bookId separados por comas. Devuelve solo los que existen, en el orden pedido. "
                  "No se combina con filtros (INVALID_FILTER) e ignora limit, offset y sort.",
    )
    view = serializers.ChoiceField(choices=["summary"], required=False,
                                   help_text="summary: ficha condensada (BookSummary) para otros micros")
    q = serializers.CharField(required=False, min_length=1, max_length=200,
                              help_text="Texto libre sobre título, autor e ISBN de cualquier edición")
    sort = serializers.ChoiceField(choices=SORT_CHOICES, required=False, default="relevance",
                                   help_text="relevance (por defecto, solo con q), title, firstPublishedYear; - invierte")


class BookDetailParams(serializers.Serializer):
    view = serializers.ChoiceField(choices=["summary"], required=False)
    edition = serializers.CharField(required=False, help_text="ISBN-13 (o ISBN-10) de la edición que se quiere ver")


class EditionListParams(PaginationParams):
    sort = serializers.ChoiceField(choices=["publishedDate", "-publishedDate"], required=False,
                                   default="-publishedDate")


class AuthorSearchParams(PaginationParams):
    q = serializers.CharField(min_length=2, max_length=100, help_text="Prefijo o parte del nombre (mínimo 2 caracteres)")


# --- Búsquedas guardadas (solo lectura en C1) ---------------------------------


class UsageSerializer(serializers.Serializer):
    used = serializers.IntegerField(min_value=0)
    limit = serializers.IntegerField(allow_null=True, help_text="null si no hay límite")


class SavedSearchSerializer(serializers.Serializer):
    id = serializers.CharField()
    name = serializers.CharField()
    criteria = serializers.DictField()
    notify = serializers.BooleanField()
    created_at = serializers.DateTimeField()
    last_match = serializers.DictField(allow_null=True)


class SavedSearchPage(paginated(SavedSearchSerializer, "SavedSearchPageBase")):
    usage = UsageSerializer(help_text="Plazas usadas y límite del plan (en C1, fijo)")
