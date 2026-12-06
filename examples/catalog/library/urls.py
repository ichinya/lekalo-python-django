from django.urls import path

from . import views

app_name = "books"
urlpatterns = [
    path("<int:shelf>/", views.shelf, name="shelf"),
]
