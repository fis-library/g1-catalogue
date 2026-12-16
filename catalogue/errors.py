"""Formato de error común: {"code", "message", "details"?} (conventions.md §3)."""
from django.http import JsonResponse
from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler


class ApiError(exceptions.APIException):
    """Error de negocio con código propio, p. ej. ApiError(404, "BOOK_NOT_FOUND", "...")."""

    def __init__(self, status_code, code, message, details=None):
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details
        super().__init__(detail=message, code=code)


# Códigos genéricos para las excepciones de DRF que no son ApiError.
DEFAULT_CODES = {
    status.HTTP_400_BAD_REQUEST: "VALIDATION_ERROR",
    status.HTTP_401_UNAUTHORIZED: "UNAUTHORIZED",
    status.HTTP_403_FORBIDDEN: "FORBIDDEN",
    status.HTTP_404_NOT_FOUND: "NOT_FOUND",
    status.HTTP_405_METHOD_NOT_ALLOWED: "METHOD_NOT_ALLOWED",
    status.HTTP_406_NOT_ACCEPTABLE: "NOT_ACCEPTABLE",
    status.HTTP_415_UNSUPPORTED_MEDIA_TYPE: "UNSUPPORTED_MEDIA_TYPE",
    status.HTTP_429_TOO_MANY_REQUESTS: "RATE_LIMITED",
}

DEFAULT_MESSAGES = {
    "VALIDATION_ERROR": "Los parámetros de la petición no son válidos.",
}


def error_body(code, message, details=None):
    body = {"code": code, "message": message}
    if details:
        body["details"] = details
    return body


def exception_handler(exc, context):
    response = drf_exception_handler(exc, context)
    if response is None:
        return None  # Error no controlado: lo convierte en 500 handler500.

    if isinstance(exc, ApiError):
        response.data = error_body(exc.code, exc.message, exc.details)
        return response

    code = DEFAULT_CODES.get(response.status_code, "ERROR")
    if isinstance(exc, exceptions.ValidationError):
        details = exc.detail if isinstance(exc.detail, dict) else {"errors": exc.detail}
        response.data = error_body(code, DEFAULT_MESSAGES[code], details)
    elif code == "UNAUTHORIZED":
        response.data = error_body(code, "Falta el token o no es válido.", {"reason": str(exc.detail)})
    else:
        response.data = error_body(code, str(exc.detail))
    return response


def not_found_view(request, exception=None):
    return JsonResponse(error_body("NOT_FOUND", "La ruta no existe."), status=404)


def server_error_view(request):
    return JsonResponse(error_body("INTERNAL_ERROR", "Error interno del servidor."), status=500)


def error_response(status_code, code, message, details=None):
    return Response(error_body(code, message, details), status=status_code)
