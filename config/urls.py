"""URL configuration for config project."""

from django.contrib import admin
from django.http import JsonResponse
from django.urls import path, include


def health(request):
    """Endpoint de salud para monitorización y despliegue."""
    return JsonResponse({'status': 'ok'})


def modelos_api(request):
    """Stub vacío para sondas locales que buscan una API tipo OpenAI."""
    return JsonResponse({'object': 'list', 'data': []})


urlpatterns = [
    path('health/', health, name='health'),
    path('v1/models', modelos_api),
    path('v1/models/', modelos_api),
    path('admin/', admin.site.urls),
    path('', include('usuarios.urls')),
    path('facturacion/', include('facturacion.urls')),
    path('alquileres/', include('alquileres.urls')),
    path('subvenciones/', include('subvenciones.urls')),
]
