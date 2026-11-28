from django.urls import path

from . import views_internas as v

urlpatterns = [
    path("resultados/", v.RecibirResultado.as_view()),
    path("eventos/", v.RecibirEvento.as_view()),
]
