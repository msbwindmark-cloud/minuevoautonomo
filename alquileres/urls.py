from django.urls import path
from . import views

app_name = 'alquileres'

urlpatterns = [
    path('', views.lista_inmuebles, name='lista_inmuebles'),
    path('inmuebles/crear/', views.crear_inmueble, name='crear_inmueble'),
    path('inmuebles/<int:pk>/', views.detalle_inmueble, name='detalle_inmueble'),
    path('inmuebles/<int:pk>/editar/', views.editar_inmueble, name='editar_inmueble'),
    path('contratos/', views.lista_contratos, name='lista_contratos'),
    path('contratos/crear/', views.crear_contrato, name='crear_contrato'),
    path('contratos/<int:pk>/', views.detalle_contrato, name='detalle_contrato'),
    path('contratos/<int:pk>/editar/', views.editar_contrato, name='editar_contrato'),
    path('inmuebles/<int:pk>/eliminar/', views.eliminar_inmueble, name='eliminar_inmueble'),
    path('contratos/<int:pk>/eliminar/', views.eliminar_contrato, name='eliminar_contrato'),
]