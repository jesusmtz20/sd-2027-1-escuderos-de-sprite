from django.urls import path

from . import views

urlpatterns = [
    path("", views.EnviosView.as_view(), name="envios"),
    path("<str:identificador>/", views.EnvioDetalleView.as_view(), name="envio-detalle"),
    path("<str:identificador>/cancelar/", views.CancelarEnvioView.as_view(), name="envio-cancelar"),
]
