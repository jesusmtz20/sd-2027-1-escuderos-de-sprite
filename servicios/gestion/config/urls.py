from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView

from logistica_comun.views import salud

urlpatterns = [
    path("salud/", salud, name="salud"),
    # API pública: el gateway enruta /api/v1/operaciones/ a este servicio
    path("api/v1/operaciones/esquema/", SpectacularAPIView.as_view(), name="esquema"),
    path("api/v1/operaciones/", include("gestion_detalles.urls")),
    # API interna: solo otros servicios, con X-Token-Interno; el gateway no la enruta
    path("interno/", include("gestion_detalles.urls_internas")),
]
