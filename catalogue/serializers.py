"""Convierten los modelos en las respuestas y validan los parámetros. De aquí sale también el OpenAPI.

Los campos van en snake_case y se publican en camelCase.
"""
from rest_framework import serializers

OBJECT_ID = r"^[a-f0-9]{24}$"
MAX_IDS = 50
MAX_OFFSET = 10_000
MAX_EDITIONS_IN_DETAIL = 20


class ErrorSerializer(serializers.Serializer):
    code = serializers.CharField(help_text="Código estable, p. ej. BOOK_NOT_FOUND")
    message = serializers.CharField()
    details = serializers.DictField(required=False)


class PaginationParams(serializers.Serializer):
    limit = serializers.IntegerField(required=False, default=20, min_value=1, max_value=100)
    offset = serializers.IntegerField(required=False, default=0, min_value=0, max_value=MAX_OFFSET)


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


class AuthorSerializer(serializers.Serializer):
    id = serializers.CharField(source="author_id")
    name = serializers.CharField()


class EditionSerializer(serializers.Serializer):
    isbn13 = serializers.CharField()
    isbn10 = serializers.CharField(allow_null=True)
    title = serializers.CharField(help_text="El de esta edición, en su idioma")
    publisher = serializers.CharField(allow_null=True)
    edition_name = serializers.CharField(allow_null=True)
    published_date = serializers.CharField(allow_null=True, help_text="YYYY, YYYY-MM o YYYY-MM-DD")
    language = serializers.CharField(allow_null=True, help_text="ISO 639-1")
    pages = serializers.IntegerField(allow_null=True)
    cover_url = serializers.URLField(allow_null=True)
    source = serializers.ChoiceField(choices=["openlibrary", "seed"], help_text="De dónde salieron los datos")
    added_at = serializers.DateTimeField()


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
    authors = serializers.ListField(child=serializers.CharField(), source="author_names")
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
    isbns = serializers.ListField(child=serializers.CharField(), help_text="Los de todas sus ediciones")
    edition = EditionSerializer(source="main_edition_data",
                                help_text="Edición que se está viendo (de momento, siempre la principal)")
    editions = EditionSerializer(many=True, source="editions_newest_first",
                                 help_text=f"Las {MAX_EDITIONS_IN_DETAIL} más recientes, de la más nueva a la más antigua")
    edition_count = serializers.IntegerField(help_text="Cuántas tiene en total")

    def to_representation(self, book):
        data = super().to_representation(book)
        data["editions"] = data["editions"][:MAX_EDITIONS_IN_DETAIL]
        return data


BookCardPage = paginated(BookCardSerializer, "BookCardPage")
BookSummaryPage = paginated(BookSummarySerializer, "BookSummaryPage")


class BookListParams(PaginationParams):
    ids = serializers.CharField(
        required=False,
        help_text="Hasta 50 bookId separados por comas. Devuelve solo los que existen, en el orden pedido. "
                  "No se combina con q (INVALID_FILTER) e ignora limit y offset.",
    )
    view = serializers.ChoiceField(choices=["summary"], required=False,
                                   help_text="summary: ficha condensada (BookSummary) para otros micros")
    q = serializers.CharField(required=False, min_length=1, max_length=200,
                              help_text="Palabras completas del título, en cualquier idioma, o del autor. Tienen que estar todas")


class BookDetailParams(serializers.Serializer):
    view = serializers.ChoiceField(choices=["summary"], required=False)
