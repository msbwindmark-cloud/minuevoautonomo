from django.urls import path
from . import views

app_name = 'subvenciones'

urlpatterns = [
    path('', views.lista_convocatorias, name='lista_convocatorias'),
    path('convocatorias/crear/', views.crear_convocatoria, name='crear_convocatoria'),
    path('convocatorias/<int:pk>/', views.detalle_convocatoria, name='detalle_convocatoria'),
    path('convocatorias/<int:pk>/editar/', views.editar_convocatoria, name='editar_convocatoria'),
    path('convocatorias/<int:pk>/eliminar/', views.eliminar_convocatoria, name='eliminar_convocatoria'),
    path('alertas/', views.lista_alertas, name='lista_alertas'),
    path('plantillas-whatsapp/', views.plantillas_whatsapp, name='plantillas_whatsapp'),
    path('plantillas-whatsapp/crear/', views.crear_plantilla_whatsapp, name='crear_plantilla_whatsapp'),
    path('plantillas-whatsapp/enviar/', views.enviar_whatsapp, name='enviar_whatsapp'),
]