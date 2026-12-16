"""Auth de transición `Bearer dummy-<userId>` (conventions.md §4), hasta que llegue el JWT de Auth."""
from dataclasses import dataclass

from rest_framework import authentication, exceptions

DUMMY_PREFIX = "dummy-"


@dataclass(frozen=True)
class TokenUser:
    id: str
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
        user_id = token.removeprefix(DUMMY_PREFIX)
        if not user_id:
            raise exceptions.AuthenticationFailed("Falta el userId en el token dummy.")
        return TokenUser(id=user_id), token

    def authenticate_header(self, request):
        # Con cabecera WWW-Authenticate, DRF responde 401 en vez de 403.
        return self.keyword
