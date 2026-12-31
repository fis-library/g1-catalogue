"""Quién hace la petición, según `Authorization: Bearer <token>` (conventions.md §4).

Acepta el JWT de Auth y, solo con ENV=local o ENV=ci, también `dummy-<userId>`.
"""
import logging
from dataclasses import dataclass

import jwt
from django.conf import settings
from rest_framework import authentication, exceptions

from .tokens import PublicKeyError, decode_access_token

DUMMY_PREFIX = "dummy-"

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TokenUser:
    """Usuario de la petición. Sale del token, sin llamar a Auth."""

    id: str
    username: str | None = None  # None con el token dummy.
    roles: tuple[str, ...] = ("user",)
    is_authenticated: bool = True


class BearerAuthentication(authentication.BaseAuthentication):
    keyword = "Bearer"

    def authenticate(self, request):
        header = authentication.get_authorization_header(request).decode("latin-1")
        if not header:
            return None
        scheme, _, token = header.partition(" ")
        token = token.strip()
        if scheme != self.keyword:
            raise exceptions.AuthenticationFailed("Usa 'Authorization: Bearer <token>'.")
        if settings.ALLOW_DUMMY_TOKEN and token.startswith(DUMMY_PREFIX):
            return self._dummy_user(token), token
        return self._jwt_user(token), token

    def _jwt_user(self, token):
        try:
            claims = decode_access_token(token)
        except jwt.ExpiredSignatureError as exc:
            raise exceptions.AuthenticationFailed("El token ha caducado.") from exc
        except jwt.PyJWTError as exc:
            raise exceptions.AuthenticationFailed("El token no es válido.") from exc
        except PublicKeyError as exc:
            # El cliente recibe el mismo 401; el aviso dice que hay que mirar la configuración o Auth.
            logger.warning("No se puede comprobar el token: %s", exc)
            raise exceptions.AuthenticationFailed("El token no se ha podido comprobar.") from exc
        return TokenUser(id=claims["sub"], username=claims["username"], roles=tuple(claims["roles"]))

    def _dummy_user(self, token):
        user_id = token.removeprefix(DUMMY_PREFIX)
        if not user_id:
            raise exceptions.AuthenticationFailed("Falta el userId en el token dummy.")
        return TokenUser(id=user_id)

    def authenticate_header(self, request):
        # Con cabecera WWW-Authenticate, DRF responde 401 en vez de 403.
        return self.keyword
