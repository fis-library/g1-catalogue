"""Validar el token de acceso que emite Auth: JWT RS256 con los claims de conventions.md §4.

Se comprueba aquí con la clave pública, sin llamar a Auth en cada petición. La clave es
`JWT_PUBLIC_KEY` y, si está vacía, la que publica Auth en `JWT_JWKS_URL`.
"""
from functools import lru_cache

import jwt
from django.conf import settings

ALGORITHM = "RS256"
ISSUER = "buks-auth"
AUDIENCE = "buks"
CLOCK_SKEW_SECONDS = 10  # Margen por si los relojes de dos máquinas no van iguales.
CLAIMS = ["sub", "username", "roles", "iss", "aud", "iat", "exp"]
JWKS_TIMEOUT_SECONDS = 3


class PublicKeyError(Exception):
    """No hay una clave pública con la que comprobar el token: el fallo no es del token."""


@lru_cache(maxsize=1)
def jwks_client(url):
    # Guarda las claves 5 minutos. Si llega un `kid` desconocido las vuelve a pedir, como mucho cada 30 s.
    return jwt.PyJWKClient(url, timeout=JWKS_TIMEOUT_SECONDS)


def get_public_key(token):
    if settings.JWT_PUBLIC_KEY:
        return settings.JWT_PUBLIC_KEY
    if not settings.JWT_JWKS_URL:
        raise PublicKeyError("Faltan JWT_PUBLIC_KEY y JWT_JWKS_URL.")
    kid = jwt.get_unverified_header(token).get("kid")
    try:
        return jwks_client(settings.JWT_JWKS_URL).get_signing_key(kid).key
    except (jwt.PyJWTError, OSError, ValueError) as exc:  # ValueError: la respuesta no es JSON.
        raise PublicKeyError(f"La clave no se ha podido obtener de JWT_JWKS_URL ({type(exc).__name__}).") from exc


def decode_access_token(token):
    """Devuelve los claims, `jwt.PyJWTError` si el token no vale o `PublicKeyError` si falla la clave."""
    try:
        return jwt.decode(
            token,
            get_public_key(token),
            algorithms=[ALGORITHM],  # Fijo: nunca el que diga la cabecera del token.
            issuer=ISSUER,
            audience=AUDIENCE,
            leeway=CLOCK_SKEW_SECONDS,
            options={"require": CLAIMS},
        )
    except jwt.InvalidKeyError as exc:
        raise PublicKeyError("JWT_PUBLIC_KEY no es una clave pública RSA en PEM.") from exc
