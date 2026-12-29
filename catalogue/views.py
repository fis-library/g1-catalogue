import re

from django.db import connection
from drf_spectacular.utils import (
    OpenApiParameter,
    OpenApiResponse,
    PolymorphicProxySerializer,
    extend_schema,
)
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from . import selectors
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


def check_ids(name, ids):
    bad = [i for i in ids if not re.fullmatch(s.OBJECT_ID, i)]
    if bad:
        raise ApiError(400, "INVALID_PARAMETER", "Hay ids mal formados.", {name: bad})


def parse_ids(raw):
    ids = [i.strip() for i in raw.split(",") if i.strip()]
    if not ids:
        raise ApiError(400, "INVALID_PARAMETER", "Hace falta al menos un id.", {"ids": raw})
    if len(ids) > s.MAX_IDS:
        raise ApiError(400, "TOO_MANY_IDS", f"Como mucho {s.MAX_IDS} ids.", {"count": len(ids)})
    check_ids("ids", ids)
    return ids


class BookListView(APIView):
    @extend_schema(
        operation_id="listBooks", tags=[TAG_BOOKS],
        summary="Buscar libros, o leer varios por id (?ids=)",
        description=(
            "Dos modos que no se combinan (`400 INVALID_FILTER`):\n\n"
            "1. **Lectura por ids**: `?ids=a,b&view=summary`, hasta 50; devuelve los que existen, en el "
            "orden pedido. `total` es el número encontrado y se ignoran `limit` y `offset`.\n"
            "2. **Búsqueda**: `q`, paginada con `limit` y `offset`. Busca en el título, en el de cualquier "
            "edición y en los autores. Tienen que estar todas las palabras y al menos una, completa; las demás "
            "pueden ser parte de otra. Con `q` ordena por relevancia; sin `q`, por título."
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
        serializer = s.BookSummarySerializer if p.get("view") == "summary" else s.BookCardSerializer

        if "ids" in p:
            if "q" in p:
                raise ApiError(400, "INVALID_FILTER", "`ids` no se combina con `q`.", {"filters": ["q"]})
            books = selectors.get_existing_books_in_order(parse_ids(p["ids"]))
            return Response({"items": serializer(books, many=True).data, "total": len(books),
                             "limit": s.MAX_IDS, "offset": 0})

        limit, offset = p["limit"], p["offset"]
        books, total = selectors.search_books(p.get("q"), limit=limit, offset=offset)
        return Response({"items": serializer(books, many=True).data,
                         "total": total, "limit": limit, "offset": offset})


class BookDetailView(APIView):
    @extend_schema(
        operation_id="getBook", tags=[TAG_BOOKS],
        summary="Ficha de un libro con sus ediciones (o condensada con view=summary)",
        description=f"`edition` es la edición principal y `editions`, las {s.MAX_EDITIONS_IN_DETAIL} más recientes.",
        parameters=[
            OpenApiParameter("bookId", {"type": "string", "pattern": s.OBJECT_ID}, OpenApiParameter.PATH),
            s.BookDetailParams,
        ],
        responses={
            200: PolymorphicProxySerializer(component_name="BookResult",
                                            serializers=[s.BookDetailSerializer, s.BookSummarySerializer],
                                            resource_type_field_name=None),
            400: BAD_REQUEST, 401: UNAUTHORIZED, 404: err("BOOK_NOT_FOUND"),
        },
    )
    def get(self, request, bookId):
        p = validated(s.BookDetailParams, request)
        check_ids("bookId", [bookId])
        book = selectors.get_book(bookId)
        if book is None:
            raise ApiError(404, "BOOK_NOT_FOUND", "No existe ningún libro con ese id.", {"bookId": bookId})
        if p.get("view") == "summary":
            return Response(s.BookSummarySerializer(book).data)
        return Response(s.BookDetailSerializer(book).data)
