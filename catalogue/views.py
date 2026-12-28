"""health y ready son definitivas; books y books/{bookId} son stubs con datos fijos (fixtures.py)."""
import re

from django.db import connection
from drf_spectacular.utils import (
    OpenApiResponse,
    PolymorphicProxySerializer,
    extend_schema,
)
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from . import fixtures
from . import serializers as s
from .errors import ApiError

TAG_SYSTEM = "Sistema"
TAG_BOOKS = "Libros"


def err(description):
    return OpenApiResponse(s.ErrorSerializer, description=description)


UNAUTHORIZED = err("UNAUTHORIZED: no hay token o no es válido")
BAD_REQUEST = err("INVALID_PARAMETER, INVALID_FILTER o TOO_MANY_IDS")


def validated(serializer_class, request):
    params = serializer_class(data=request.query_params)
    if not params.is_valid():
        raise ApiError(400, "INVALID_PARAMETER", "Hay parámetros no válidos.", params.errors)
    return params.validated_data


# --- Sistema ------------------------------------------------------------------


def mongo_ping():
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
        except Exception as exc:  # Cualquier fallo de Mongo es 503.
            raise ApiError(503, "NOT_READY", "No hay conexión con la base de datos.",
                           {"mongo": type(exc).__name__}) from exc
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
            "1. **Lectura por ids**: `?ids=a,b&view=summary`, hasta 50; devuelve los que existen, en el "
            "orden pedido. `total` es el número encontrado y se ignoran `limit` y `offset`.\n"
            "2. **Búsqueda**: `q`, paginada con `limit` y `offset`.\n\n"
            "Stub C1: datos fijos y `q` solo busca en el título. Filtros y orden llegan con C5."
        ),
        parameters=[s.BookListParams],
        responses={
            200: PolymorphicProxySerializer(component_name="BookListResult",
                                            serializers=[s.BookCardPage, s.BookSummaryPage],
                                            resource_type_field_name=None),
            400: BAD_REQUEST, 401: UNAUTHORIZED,
        },
    )
    def get(self, request):
        p = validated(s.BookListParams, request)
        to_dict = fixtures.book_summary if p.get("view") == "summary" else fixtures.book_card

        if "ids" in p:
            if "q" in p:
                raise ApiError(400, "INVALID_FILTER", "`ids` no se combina con `q`.", {"filters": ["q"]})
            books = fixtures.get_books(parse_ids(p["ids"]))
            return Response({"items": [to_dict(b) for b in books], "total": len(books),
                             "limit": s.MAX_IDS, "offset": 0})

        books = fixtures.search(p.get("q"))
        limit, offset = p["limit"], p["offset"]
        return Response({"items": [to_dict(b) for b in books[offset:offset + limit]],
                         "total": len(books), "limit": limit, "offset": offset})


class BookDetailView(APIView):
    @extend_schema(
        operation_id="getBook", tags=[TAG_BOOKS],
        summary="Ficha de un libro con sus ediciones (o condensada con view=summary)",
        description="Stub C1: datos fijos y siempre la edición principal. `?edition=` llega con C6.",
        parameters=[s.BookDetailParams],
        responses={
            200: PolymorphicProxySerializer(component_name="BookResult",
                                            serializers=[s.BookDetailSerializer, s.BookSummarySerializer],
                                            resource_type_field_name=None),
            400: BAD_REQUEST, 401: UNAUTHORIZED, 404: err("BOOK_NOT_FOUND"),
        },
    )
    def get(self, request, bookId):
        p = validated(s.BookDetailParams, request)
        book = fixtures.get_book(bookId)
        if book is None:
            raise ApiError(404, "BOOK_NOT_FOUND", "No existe ningún libro con ese id.", {"bookId": bookId})
        if p.get("view") == "summary":
            return Response(fixtures.book_summary(book))
        return Response(fixtures.book_detail(book))
