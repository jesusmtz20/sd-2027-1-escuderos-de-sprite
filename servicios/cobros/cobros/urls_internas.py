from django.urls import path

from . import views_internas as v

urlpatterns = [
    path("cotizaciones/", v.CotizarInterno.as_view()),
    path("transacciones/preautorizar/", v.Preautorizar.as_view()),
    path("transacciones/anular-por-referencia/", v.AnularPorReferencia.as_view()),
    path("transacciones/<uuid:transaccion_id>/capturar/", v.Capturar.as_view()),
    path("transacciones/<uuid:transaccion_id>/anular/", v.Anular.as_view()),
    path("transacciones/<uuid:transaccion_id>/reembolsar/", v.Reembolsar.as_view()),
]
