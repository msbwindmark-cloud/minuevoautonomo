from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import Usuario, AuditLog, DestinatarioCopia, SolicitudAlta, EmailLog


@admin.register(Usuario)
class UsuarioAdmin(BaseUserAdmin):
    list_display = ('username', 'email', 'tipo_usuario', 'activo_fiscal', 'is_staff', 'is_superuser')
    list_filter = ('tipo_usuario', 'activo_fiscal', 'is_staff', 'is_superuser')
    fieldsets = BaseUserAdmin.fieldsets + (
        ('Datos fiscales', {
            'fields': (
                'tipo_usuario', 'numero_colegiado', 'direccion_fiscal', 'codigo_postal',
                'poblacion', 'provincia', 'pais', 'activo_fiscal', 'fecha_ultima_act_fiscal',
            ),
        }),
    )
    add_fieldsets = BaseUserAdmin.add_fieldsets + (
        ('Datos fiscales', {'fields': ('email', 'tipo_usuario')}),
    )


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ('fecha_hora', 'usuario', 'accion', 'modelo_afectado', 'registro_id', 'campo_cambiado')
    list_filter = ('accion', 'modelo_afectado')
    search_fields = ('usuario__username', 'modelo_afectado', 'campo_cambiado', 'valor_nuevo', 'valor_anterior')
    readonly_fields = [campo.name for campo in AuditLog._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(DestinatarioCopia)
class DestinatarioCopiaAdmin(admin.ModelAdmin):
    list_display = ('email', 'activo', 'creado_en')
    list_editable = ('activo',)
    search_fields = ('email',)


@admin.register(SolicitudAlta)
class SolicitudAltaAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'apellidos', 'email', 'estado', 'creado_en', 'revisado_por')
    list_filter = ('estado',)
    search_fields = ('nombre', 'apellidos', 'email')
    readonly_fields = ('creado_en', 'revisado_en', 'revisado_por')


@admin.register(EmailLog)
class EmailLogAdmin(admin.ModelAdmin):
    list_display = ('fecha_hora', 'tipo', 'destinatarios', 'asunto', 'estado', 'usuario')
    list_filter = ('tipo', 'estado')
    search_fields = ('destinatarios', 'asunto', 'error')
    readonly_fields = ('fecha_hora', 'tipo', 'destinatarios', 'asunto', 'estado', 'error', 'usuario')
