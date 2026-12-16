from django.urls import path
from drf_spectacular.views import SpectacularJSONAPIView, SpectacularSwaggerView
from rest_framework.permissions import AllowAny

from . import views

urlpatterns = [
    path("health", views.HealthView.as_view(), name="health"),
    path("ready", views.ReadyView.as_view(), name="ready"),
    path("openapi.json", SpectacularJSONAPIView.as_view(authentication_classes=[], permission_classes=[AllowAny]), name="openapi"),
    path("docs", SpectacularSwaggerView.as_view(url_name="openapi", authentication_classes=[], permission_classes=[AllowAny]), name="docs"),
    path("books", views.BookListView.as_view(), name="book-list"),
    # books/new va antes que books/<bookId> para que "new" no se tome como id.
    path("books/new", views.NewBookListView.as_view(), name="book-new"),
    path("books/<str:bookId>", views.BookDetailView.as_view(), name="book-detail"),
    path("books/<str:bookId>/editions", views.BookEditionsView.as_view(), name="book-editions"),
    path("editions/<str:isbn>", views.EditionDetailView.as_view(), name="edition-detail"),
    path("genres", views.GenreListView.as_view(), name="genre-list"),
    path("authors", views.AuthorListView.as_view(), name="author-list"),
    path("saved-searches", views.SavedSearchListView.as_view(), name="saved-search-list"),
]
