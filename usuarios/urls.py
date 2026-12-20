from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy

from . import views

app_name = 'usuarios'

urlpatterns = [
    # Raíz del sitio
    path('', views.inicio, name='inicio'),

    # Autenticación
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('verificar-otp/', views.verificar_otp, name='verificar_otp'),

    # Recuperación de contraseña
    path('password-reset/', auth_views.PasswordResetView.as_view(
        template_name='usuarios/password_reset.html',
        email_template_name='usuarios/password_reset_email.html',
        subject_template_name='usuarios/password_reset_subject.txt',
        success_url=reverse_lazy('usuarios:password_reset_done'),
    ), name='password_reset'),
    path('password-reset/done/', auth_views.PasswordResetDoneView.as_view(
        template_name='usuarios/password_reset_done.html',
    ), name='password_reset_done'),
    path('password-reset/<uidb64>/<token>/', auth_views.PasswordResetConfirmView.as_view(
        template_name='usuarios/password_reset_confirm.html',
        success_url=reverse_lazy('usuarios:password_reset_complete'),
    ), name='password_reset_confirm'),
    path('password-reset/complete/', auth_views.PasswordResetCompleteView.as_view(
        template_name='usuarios/password_reset_complete.html',
    ), name='password_reset_complete'),

    # Perfil y usuario
    path('perfil/', views.perfil_fiscal_view, name='perfil'),
    path('crear-usuario/', views.crear_usuario, name='crear_usuario'),
    path('dashboard/', views.dashboard, name='dashboard'),

    # Notificaciones
    path('notificaciones/', views.notificaciones, name='notificaciones'),
    path('notificaciones/marcar-leidas/', views.marcar_alertas_leidas, name='marcar_alertas_leidas'),
    path('notificaciones/<int:pk>/leer/', views.marcar_notificacion_leida, name='marcar_notificacion_leida'),
    path('notificacion/<int:pk>/leer/', views.marcar_notificacion_leida, name='marcar_notificacion_leida'),

    # Copias de seguridad y auditoría
    path('copias-seguridad/', views.copias_seguridad, name='copias_seguridad'),
    path('copias-seguridad/resumen-semanal/', views.enviar_resumen_semanal, name='enviar_resumen_semanal'),
    path('auditoria/', views.auditoria, name='auditoria'),
    path('historial-emails/', views.historial_emails, name='historial_emails'),
    path('permisos-roles/', views.permisos_roles, name='permisos_roles'),
    path('ayuda/pdf/', views.ayuda_pdf, name='ayuda_pdf'),
    path('buscar/', views.buscar_global, name='buscar_global'),

    # Solicitudes de alta
    path('solicitar-alta/', views.solicitar_alta, name='solicitar_alta'),
    path('solicitudes-alta/', views.solicitudes_alta, name='solicitudes_alta'),

]