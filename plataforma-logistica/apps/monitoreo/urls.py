from django.urls import path

from . import views

urlpatterns = [
    path("<str:guia>/", views.RastreoPublicoView.as_view(), name="monitoreo-rastreo"),
]
