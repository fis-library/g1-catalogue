from django.conf import settings
from django.urls import include, path

urlpatterns = [
    path(settings.API_PREFIX, include("catalogue.urls")),
]

handler404 = "catalogue.errors.not_found_view"
handler500 = "catalogue.errors.server_error_view"
