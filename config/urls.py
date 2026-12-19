"""URL configuration for config project."""

from django.contrib import admin
from django.http import JsonResponse
from django.urls import path, include


def health(request):
    """Endpoint de salud para monitorización y despliegue."""
    return JsonResponse({'status': 'ok'})


urlpatterns = [
    path('health/', health, name='health'),
    path('admin/', admin.site.urls),
    path('', include('usuarios.urls')),
    path('facturacion/', include('facturacion.urls')),
    path('alquileres/', include('alquileres.urls')),
    path('subvenciones/', include('subvenciones.urls')),
]
