from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.common.views import salud

urlpatterns = [
    path("admin/", admin.site.urls),
    path("salud/", salud, name="salud"),
    # API por módulo (en la fase distribuida, el API Gateway enrutará estos prefijos)
    path("api/v1/envios/", include("apps.registro.urls")),
    path("api/v1/cobros/", include("apps.cobros.urls")),
    path("api/v1/operaciones/", include("apps.gestion_detalles.urls")),
    path("api/v1/monitoreo/", include("apps.monitoreo.urls")),
    path("api/v1/notificaciones/", include("apps.notificaciones.urls")),
    # Documentación interactiva: sirve como "cliente" para probar las historias de usuario
    path("api/esquema/", SpectacularAPIView.as_view(), name="esquema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="esquema"), name="docs"),
]
