from django.contrib import admin
from .models import Convocatoria, AlertaSubvencion, WhatsAppTemplate


@admin.register(Convocatoria)
class ConvocatoriaAdmin(admin.ModelAdmin):
    list_display = ('titulo', 'entidad_Convocante', 'class_convocatoria', 'estado', 'fecha_publicacion', 'importe_total')
    list_filter = ('estado', 'class_convocatoria', 'fecha_publicacion')
    search_fields = ('titulo', 'descripcion', 'entidad_Convocante', 'requisitos')
    readonly_fields = ('fecha_publicacion', 'creado_en', 'actualizado_en')
    date_hierarchy = 'fecha_publicacion'
    ordering = ['-fecha_publicacion']

    class Media:
        js = ('admin/js/core.js',)


@admin.register(AlertaSubvencion)
class AlertaSubvencionAdmin(admin.ModelAdmin):
    list_display = ('usuario', 'convocatoria', 'titulo', 'leida', 'fecha_alerta')
    list_filter = ('leida', 'fecha_alerta')
    search_fields = ('titulo', 'descripcion', 'usuario__nombre')
    raw_id_fields = ('usuario', 'convocatoria')
    ordering = ['-fecha_alerta']

    class Media:
        js = ('admin/js/core.js',)


@admin.register(WhatsAppTemplate)
class WhatsAppTemplateAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'activa', 'fecha_creacion', 'fecha_ultimo_uso')
    list_filter = ('activa', 'fecha_creacion')
    search_fields = ('nombre', 'descripcion', 'contenido')
    list_editable = ('activa',)
    ordering = ['nombre']

    class Media:
        js = ('admin/js/core.js',)