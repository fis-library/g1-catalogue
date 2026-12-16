from django.apps import AppConfig


class CatalogueConfig(AppConfig):
    name = "catalogue"

    def ready(self):
        from . import schema  # noqa: F401  Registra el esquema de auth en el OpenAPI.
