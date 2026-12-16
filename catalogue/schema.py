"""Extensiones de drf-spectacular."""
from drf_spectacular.extensions import OpenApiAuthenticationExtension


class DummyBearerScheme(OpenApiAuthenticationExtension):
    target_class = "catalogue.authentication.DummyBearerAuthentication"
    name = "bearerAuth"

    def get_security_definition(self, auto_schema):
        return {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "JWT",
            "description": "De momento, `dummy-<userId>`. Más adelante, el JWT RS256 de Auth.",
        }
