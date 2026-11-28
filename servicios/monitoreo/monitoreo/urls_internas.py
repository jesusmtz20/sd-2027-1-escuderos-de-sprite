from django.urls import path

from . import views_internas as v

urlpatterns = [
    path("eventos/", v.RecibirEvento.as_view()),
]
