from django.urls import path
from . import views

app_name = 'usuarios'

urlpatterns = [
    # Raíz del sitio
    path('', views.inicio, name='inicio'),

    # Autenticación
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),

    # Perfil y usuario
    path('perfil/', views.perfil_fiscal_view, name='perfil'),
    path('dashboard/', views.dashboard, name='dashboard'),

    # Notificaciones
    path('notificaciones/', views.notificaciones, name='notificaciones'),
    path('notificacion/<int:pk>/leer/', views.marcar_notificacion_leida, name='marcar_notificacion_leida'),

    # Calendario de vencimientos
    path('calendario-vencimientos/', views.calendario_vencimientos, name='calendario_vencimientos'),
]