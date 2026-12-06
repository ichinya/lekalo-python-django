from django.urls import include, path
from library import views

urlpatterns = [
    path("welcome", views.welcome, name="welcome"),
    path("shelves/", include("library.urls", namespace="library")),
]
