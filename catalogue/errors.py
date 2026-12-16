"""Formato de error común: {"code", "message", "details"?} (conventions.md §3)."""
from django.http import JsonResponse
from rest_framework import exceptions
from rest_framework.views import exception_handler as drf_exception_handler


class ApiError(exceptions.APIException):
    def __init__(self, status_code, code, message, details=None):
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details
        super().__init__(detail=message, code=code)


DEFAULT_CODES = {
    400: "VALIDATION_ERROR",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
}


def error_body(code, message, details=None):
    body = {"code": code, "message": message}
    if details:
        body["details"] = details
    return body


def exception_handler(exc, context):
    response = drf_exception_handler(exc, context)
    if response is None:
        return None

    if isinstance(exc, ApiError):
        response.data = error_body(exc.code, exc.message, exc.details)
    elif response.status_code == 401:
        response.data = error_body("UNAUTHORIZED", "Falta el token o no es válido.", {"reason": str(exc.detail)})
    else:
        code = DEFAULT_CODES.get(response.status_code, "ERROR")
        response.data = error_body(code, str(exc.detail))
    return response


def not_found_view(request, exception=None):
    return JsonResponse(error_body("NOT_FOUND", "La ruta no existe."), status=404)


def server_error_view(request):
    return JsonResponse(error_body("INTERNAL_ERROR", "Error interno del servidor."), status=500)
