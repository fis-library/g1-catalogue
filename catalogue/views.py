"""Vistas del micro de Catálogo.

health y ready son definitivas. El resto son stubs de C1 que leen del JSON
fijo (repository.py) con la forma del contrato `docs/openapi/catalogue.yaml`.
Todo lo que no es health, ready u OpenAPI pide `Authorization: Bearer ...`.
"""
import re

from django.db import connection
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, PolymorphicProxySerializer, extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from . import repository as repo
from . import serializers as s
from .errors import ApiError, error_response
from .isbn import to_isbn13

TAG_SYSTEM = "Sistema"
TAG_BOOKS = "Libros"
TAG_EDITIONS = "Ediciones"
TAG_FILTERS = "Filtros"
TAG_SAVED = "Búsquedas guardadas"
EDITIONS_IN_DETAIL = 20


def err(description):
    return OpenApiResponse(s.ErrorSerializer, description=description)


UNAUTHORIZED = err("UNAUTHORIZED: no hay token o no es válido")
BAD_REQUEST = err("INVALID_PARAMETER, INVALID_FILTER, INVALID_ISBN o TOO_MANY_IDS")


def validated(serializer_class, request):
    params = serializer_class(data=request.query_params)
    if not params.is_valid():
        raise ApiError(400, "INVALID_PARAMETER", "Hay parámetros no válidos.", params.errors)
    return params.validated_data


def page(items, limit, offset):
    return {"items": items[offset:offset + limit], "total": len(items), "limit": limit, "offset": offset}


def require_isbn13(raw):
    isbn13 = to_isbn13(raw)
    if not isbn13:
        raise ApiError(400, "INVALID_ISBN", "El ISBN no es válido.", {"isbn": raw})
    return isbn13


# --- Sistema ------------------------------------------------------------------


def mongo_ping():
    """Comprueba que MongoDB responde. Lanza una excepción si no."""
    connection.ensure_connection()
    connection.database.command("ping")


class HealthView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(operation_id="getHealth", tags=[TAG_SYSTEM], auth=[],
                   summary="Liveness (no toca la base de datos)", responses={200: s.HealthSerializer})
    def get(self, request):
        return Response({"status": "ok"})


class ReadyView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(operation_id="getReady", tags=[TAG_SYSTEM], auth=[],
                   summary="Readiness (conecta con MongoDB)",
                   responses={200: s.HealthSerializer, 503: err("NOT_READY: no conecta con MongoDB")})
    def get(self, request):
        try:
            mongo_ping()
        except Exception as exc:  # noqa: BLE001  Cualquier fallo de Mongo es 503.
            return error_response(status.HTTP_503_SERVICE_UNAVAILABLE, "NOT_READY",
                                  "No hay conexión con la base de datos.", {"mongo": type(exc).__name__})
        return Response({"status": "ok"})


# --- Libros -------------------------------------------------------------------


def parse_ids(raw):
    ids = [i.strip() for i in raw.split(",") if i.strip()]
    if not ids:
        raise ApiError(400, "INVALID_PARAMETER", "Hace falta al menos un id.", {"ids": raw})
    if len(ids) > s.MAX_IDS:
        raise ApiError(400, "TOO_MANY_IDS", f"Como mucho {s.MAX_IDS} ids.", {"count": len(ids)})
    bad = [i for i in ids if not re.fullmatch(s.OBJECT_ID, i)]
    if bad:
        raise ApiError(400, "INVALID_PARAMETER", "Hay ids mal formados.", {"ids": bad})
    return ids


class BookListView(APIView):
    @extend_schema(
        operation_id="listBooks", tags=[TAG_BOOKS],
        summary="Buscar libros, o leer varios por id (?ids=)",
        description=(
            "Dos modos que no se combinan (`400 INVALID_FILTER`):\n\n"
            "1. **Lectura por ids** (C7): `?ids=a,b&view=summary`, hasta 50; devuelve los que existen, en el "
            "orden pedido. `total` es el número encontrado y se ignoran `limit`, `offset` y `sort`.\n"
            "2. **Búsqueda** (C2): `q`, `genre`, `author`, `language`, `yearFrom`, `yearTo` y `sort`.\n\n"
            "Stub C1: aún no aplica las restricciones de plan de SPACE (`403 FEATURE_NOT_IN_PLAN`)."
        ),
        parameters=[s.BookSearchParams],
        responses={
            200: PolymorphicProxySerializer(component_name="BookListResult",
                                            serializers=[s.BookCardPage, s.BookSummaryPage],
                                            resource_type_field_name=None),
            400: BAD_REQUEST, 401: UNAUTHORIZED,
        },
    )
    def get(self, request):
        p = validated(s.BookSearchParams, request)
        to_dict = repo.book_summary if p.get("view") == "summary" else repo.book_card
        catalogue = repo.get_catalogue()

        if "ids" in p:
            mixed = [f for f in s.SEARCH_FILTERS if f in request.query_params]
            if mixed:
                raise ApiError(400, "INVALID_FILTER", "`ids` no se combina con filtros de búsqueda.",
                               {"filters": mixed})
            books = catalogue.get_books(parse_ids(p["ids"]))
            return Response({"items": [to_dict(b) for b in books], "total": len(books),
                             "limit": s.MAX_IDS, "offset": 0})

        books = catalogue.search(
            q=p.get("q"), genre=p.get("genre"), author=p.get("author"), language=p.get("language"),
            year_from=p.get("yearFrom"), year_to=p.get("yearTo"), sort=p["sort"],
        )
        return Response(page([to_dict(b) for b in books], p["limit"], p["offset"]))


class NewBookListView(APIView):
    @extend_schema(
        operation_id="listNewBooks", tags=[TAG_BOOKS],
        summary="Novedades (libros de la última actualización periódica)",
        description="C1 y C5, con los mismos filtros que la búsqueda. Stub C1: sin restricciones de plan.",
        parameters=[s.BookFilterParams],
        responses={200: s.BookCardPage, 400: BAD_REQUEST, 401: UNAUTHORIZED},
    )
    def get(self, request):
        p = validated(s.BookFilterParams, request)
        books = repo.get_catalogue().search(
            genre=p.get("genre"), author=p.get("author"), language=p.get("language"),
            year_from=p.get("yearFrom"), year_to=p.get("yearTo"), sort="-firstPublishedYear",
            only_last_update=True,
        )
        return Response(page([repo.book_card(b) for b in books], p["limit"], p["offset"]))


def get_book_or_404(book_id):
    book = repo.get_catalogue().get_book(book_id)
    if book is None:
        raise ApiError(404, "BOOK_NOT_FOUND", "No existe ningún libro con ese id.", {"bookId": book_id})
    return book


class BookDetailView(APIView):
    @extend_schema(
        operation_id="getBook", tags=[TAG_BOOKS],
        summary="Ficha de un libro con sus ediciones (o condensada con view=summary)",
        parameters=[s.BookDetailParams],
        responses={
            200: PolymorphicProxySerializer(component_name="BookResult",
                                            serializers=[s.BookDetailSerializer, s.BookSummarySerializer],
                                            resource_type_field_name=None),
            400: BAD_REQUEST, 401: UNAUTHORIZED,
            404: err("BOOK_NOT_FOUND, o EDITION_NOT_FOUND si ?edition= no es de este libro"),
        },
    )
    def get(self, request, bookId):
        p = validated(s.BookDetailParams, request)
        book = get_book_or_404(bookId)
        if p.get("view") == "summary":
            return Response(repo.book_summary(book))
        if "edition" in p:
            isbn13 = require_isbn13(p["edition"])
            edition = next((e for e in book["editions"] if e["isbn13"] == isbn13), None)
            if edition is None:
                raise ApiError(404, "EDITION_NOT_FOUND", "Esa edición no pertenece a este libro.",
                               {"bookId": bookId, "isbn13": isbn13})
        else:
            edition = repo.main_edition(book)
        return Response(repo.book_detail(book, edition, max_editions=EDITIONS_IN_DETAIL))


class BookEditionsView(APIView):
    @extend_schema(
        operation_id="listBookEditions", tags=[TAG_BOOKS], summary="Ediciones de un libro, paginadas",
        parameters=[s.EditionListParams],
        responses={200: s.EditionPage, 400: BAD_REQUEST, 401: UNAUTHORIZED, 404: err("BOOK_NOT_FOUND")},
    )
    def get(self, request, bookId):
        p = validated(s.EditionListParams, request)
        book = get_book_or_404(bookId)
        editions = repo.editions_newest_first(book)
        if p["sort"] == "publishedDate":
            editions.reverse()
        return Response(page(editions, p["limit"], p["offset"]))


class EditionDetailView(APIView):
    @extend_schema(
        operation_id="getEditionByIsbn", tags=[TAG_EDITIONS],
        summary="¿Está este ISBN en el catálogo? (no gasta nada)",
        description="Acepta ISBN-10 o ISBN-13, con o sin guiones. Devuelve la edición y el `bookId` de su libro.",
        parameters=[OpenApiParameter("isbn", str, OpenApiParameter.PATH, description="ISBN-10 o ISBN-13")],
        responses={200: s.EditionLookupSerializer, 400: BAD_REQUEST, 401: UNAUTHORIZED,
                   404: err("EDITION_NOT_FOUND: ese ISBN no está en el catálogo")},
    )
    def get(self, request, isbn):
        isbn13 = require_isbn13(isbn)
        book, edition = repo.get_catalogue().find_edition(isbn13)
        if edition is None:
            raise ApiError(404, "EDITION_NOT_FOUND", "Ese ISBN no está en el catálogo.", {"isbn13": isbn13})
        return Response({"book_id": book["id"], **edition})


# --- Filtros ------------------------------------------------------------------


class GenreListView(APIView):
    @extend_schema(operation_id="listGenres", tags=[TAG_FILTERS], summary="Géneros para el filtro",
                   parameters=[s.PaginationParams], responses={200: s.GenrePage, 401: UNAUTHORIZED})
    def get(self, request):
        p = validated(s.PaginationParams, request)
        return Response(page(repo.get_catalogue().genres(), p["limit"], p["offset"]))


class AuthorListView(APIView):
    @extend_schema(operation_id="listAuthors", tags=[TAG_FILTERS], summary="Autocompletar autores",
                   parameters=[s.AuthorSearchParams],
                   responses={200: s.AuthorPage, 400: BAD_REQUEST, 401: UNAUTHORIZED})
    def get(self, request):
        p = validated(s.AuthorSearchParams, request)
        return Response(page(repo.get_catalogue().authors(p["q"]), p["limit"], p["offset"]))


# --- Búsquedas guardadas ------------------------------------------------------


class SavedSearchListView(APIView):
    @extend_schema(
        operation_id="listSavedSearches", tags=[TAG_SAVED], summary="Mis búsquedas guardadas y el uso del plan",
        description="Stub C1: devuelve siempre una lista vacía. El resto de rutas de búsquedas guardadas llega con su tarea.",
        parameters=[s.PaginationParams],
        responses={200: s.SavedSearchPage, 401: UNAUTHORIZED},
    )
    def get(self, request):
        p = validated(s.PaginationParams, request)
        return Response({**page([], p["limit"], p["offset"]), "usage": {"used": 0, "limit": 0}})
