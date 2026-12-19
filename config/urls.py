"""URL configuration for config project."""

from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('usuarios.urls')),
    path('facturacion/', include('facturacion.urls')),
    path('alquileres/', include('alquileres.urls')),
    path('subvenciones/', include('subvenciones.urls')),
]