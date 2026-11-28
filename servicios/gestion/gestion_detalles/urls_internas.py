from django.urls import path

from . import views_internas as v

urlpatterns = [
    path("envios/", v.RegistrarEnvio.as_view()),
    path("envios/<str:guia>/estado/", v.EstadoEnvio.as_view()),
    path("envios/<str:guia>/cancelar-por-cliente/", v.CancelarPorCliente.as_view()),
    path("envios/<str:guia>/cancelar-por-sistema/", v.CancelarPorSistema.as_view()),
    path("outbox/", v.EstadoOutbox.as_view()),
]
