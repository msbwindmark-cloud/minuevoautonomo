from django.contrib import admin
from .models import Cliente, Factura, LineaFactura, Gasto


class LineaFacturaInline(admin.TabularInline):
    model = LineaFactura
    extra = 1
    fields = ('descripcion', 'cantidad', 'precio_unitario', 'iva', 'irpf', 'subtotal')


@admin.register(Cliente)
class ClienteAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'nif_cif', 'email', 'tipo', 'creado_en')
    search_fields = ('nombre', 'nif_cif', 'email')
    list_filter = ('tipo',)
    ordering = ['nombre']


@admin.register(Factura)
class FacturaAdmin(admin.ModelAdmin):
    list_display = (
        'numero_completo', 'fecha_expedicion', 'cliente', 'estado',
        'base_imponible', 'iva_total', 'irpf_total', 'total', 'creado_en'
    )
    list_filter = ('estado', 'fecha_expedicion', 'cliente')
    search_fields = ('numero', 'serie', 'cliente__nombre', 'cliente__nif_cif')
    readonly_fields = ('hash_encadenado', 'codigo_qr_texto', 'creado_en', 'actualizado_en')
    inlines = [LineaFacturaInline]
    ordering = ['-fecha_expedicion', '-numero']


@admin.register(LineaFactura)
class LineaFacturaAdmin(admin.ModelAdmin):
    list_display = ('factura', 'descripcion', 'cantidad', 'precio_unitario', 'iva', 'irpf', 'subtotal')
    list_filter = ('iva', 'irpf')
    search_fields = ('descripcion', 'factura__numero')
    ordering = ['-factura__fecha_expedicion']


@admin.register(Gasto)
class GastoAdmin(admin.ModelAdmin):
    list_display = ('proveedor', 'fecha', 'base_imponible', 'iva_deducible', 'categoria', 'creado_en')
    list_filter = ('fecha', 'categoria')
    search_fields = ('proveedor', 'categoria')
    ordering = ['-fecha']