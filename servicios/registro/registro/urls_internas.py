from django.urls import path

from . import views_internas as v

urlpatterns = [
    path("envios/<str:guia>/datos-logisticos/", v.DatosLogisticos.as_view()),
]
