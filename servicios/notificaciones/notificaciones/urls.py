from django.urls import path

from . import views

urlpatterns = [
    path("", views.NotificacionesView.as_view(), name="notificaciones"),
]
