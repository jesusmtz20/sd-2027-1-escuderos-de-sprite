from django.urls import path

from . import views

urlpatterns = [
    path("envios/", views.EnviosOperativosView.as_view(), name="operaciones-envios"),
    path("envios/<str:guia>/", views.EnvioOperativoDetalleView.as_view(), name="operaciones-envio"),
    path("envios/<str:guia>/eventos/", views.EventosEnvioView.as_view(), name="operaciones-eventos"),
    path("repartidores/", views.RepartidoresView.as_view(), name="operaciones-repartidores"),
    path("sucursales/", views.SucursalesView.as_view(), name="operaciones-sucursales"),
]
