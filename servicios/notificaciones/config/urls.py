from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView

from logistica_comun.views import salud

urlpatterns = [
    path("salud/", salud, name="salud"),
    # API pública: el gateway enruta /api/v1/notificaciones/ a este servicio
    path("api/v1/notificaciones/esquema/", SpectacularAPIView.as_view(), name="esquema"),
    path("api/v1/notificaciones/", include("notificaciones.urls")),
    # API interna: solo otros servicios, con X-Token-Interno; el gateway no la enruta
    path("interno/", include("notificaciones.urls_internas")),
]
