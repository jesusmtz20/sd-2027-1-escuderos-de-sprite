from django.urls import path

from . import views

urlpatterns = [
    path("cotizaciones/", views.CotizacionView.as_view(), name="cobros-cotizar"),
    path("tarifas/", views.TarifasView.as_view(), name="cobros-tarifas"),
    path("transacciones/", views.TransaccionesView.as_view(), name="cobros-transacciones"),
    path("transacciones/<uuid:transaccion_id>/", views.TransaccionDetalleView.as_view(), name="cobros-transaccion"),
]
