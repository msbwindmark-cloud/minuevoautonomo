from django.contrib import admin
from .models import Inmueble, Contrato


@admin.register(Inmueble)
class InmuebleAdmin(admin.ModelAdmin):
    list_display = ('titulo', 'tipo', 'precio_mes', 'superficie', 'activo', 'fecha_alta')
    list_filter = ('tipo', 'activo', 'fecha_alta')
    search_fields = ('titulo', 'descripcion', 'direccion')
    readonly_fields = ('fecha_alta',)
    ordering = ['-fecha_alta']
    
    class Media:
        # FAB flotante solo para superusuarios (se controla en la template)
        js = ('admin/js/core.js',)


@admin.register(Contrato)
class ContratoAdmin(admin.ModelAdmin):
    list_display = ('inmueble', 'titular', 'fecha_inicio', 'fecha_fin', 'estado', 'dias_restantes')
    list_filter = ('estado', 'fecha_inicio', 'fecha_fin')
    search_fields = ('inmueble__titulo', 'titular__nombre')
    readonly_fields = ('fecha_creacion', 'fecha_actualizacion', 'dias_restantes')
    ordering = ['-fecha_inicio']
    date_hierarchy = 'fecha_inicio'
    
    class Media:
        js = ('admin/js/core.js',)