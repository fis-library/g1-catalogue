"""Autenticación de transición: `Authorization: Bearer dummy-<userId>` (conventions.md §4).

Se sustituye por la validación del JWT RS256 de Auth cuando esté listo.
Sin cabecera, la petición es anónima (request.user es None) y el permiso por
defecto (IsAuthenticated) responde 401. health, ready y OpenAPI son públicos.
"""
from dataclasses import dataclass, field

from rest_framework import authentication, exceptions

DUMMY_PREFIX = "dummy-"


@dataclass(frozen=True)
class TokenUser:
    id: str
    roles: list = field(default_factory=lambda: ["user"])
    is_authenticated: bool = True


class DummyBearerAuthentication(authentication.BaseAuthentication):
    keyword = "Bearer"

    def authenticate(self, request):
        header = authentication.get_authorization_header(request).decode("latin-1")
        if not header:
            return None
        scheme, _, token = header.partition(" ")
        token = token.strip()
        if scheme != self.keyword or not token.startswith(DUMMY_PREFIX):
            raise exceptions.AuthenticationFailed("Token no válido. Usa 'Bearer dummy-<userId>'.")
        user_id = token[len(DUMMY_PREFIX):]
        if not user_id:
            raise exceptions.AuthenticationFailed("Falta el userId en el token dummy.")
        return TokenUser(id=user_id), token

    def authenticate_header(self, request):
        return self.keyword  # Para que DRF devuelva 401 y no 403.

