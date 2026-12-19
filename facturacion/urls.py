from django.urls import path
from . import views

app_name = 'facturacion'

urlpatterns = [
    # Clientes
    path('clientes/', views.lista_clientes, name='lista_clientes'),
    path('clientes/crear/', views.crear_cliente, name='crear_cliente'),
    path('clientes/<int:pk>/', views.detalle_cliente, name='detalle_cliente'),
    path('clientes/<int:pk>/editar/', views.editar_cliente, name='editar_cliente'),
    path('clientes/<int:pk>/eliminar/', views.eliminar_cliente, name='eliminar_cliente'),

    # Facturas
    path('facturas/', views.lista_facturas, name='lista_facturas'),
    path('facturas/accion-lote/', views.facturas_accion_lote, name='facturas_accion_lote'),
    path('facturas/crear/', views.crear_factura, name='crear_factura'),
    path('facturas/<int:pk>/', views.detalle_factura, name='detalle_factura'),
    path('facturas/<int:pk>/duplicar/', views.duplicar_factura, name='duplicar_factura'),
    path('facturas/<int:pk>/convertir-presupuesto/', views.convertir_presupuesto, name='convertir_presupuesto'),
    path('facturas/<int:pk>/pago/', views.registrar_pago, name='registrar_pago'),
    path('facturas/<int:pk>/editar/', views.editar_factura, name='editar_factura'),
    path('facturas/<int:pk>/eliminar/', views.eliminar_factura, name='eliminar_factura'),
    path('facturas/<int:pk>/pdf/', views.factura_pdf, name='factura_pdf'),
    path('facturas/<int:pk>/rectificar/', views.rectificar_factura, name='rectificar_factura'),
    path('facturas/<int:pk>/email-cobro/', views.generar_email_cobro, name='generar_email_cobro'),
    path('exportar-excel/gastos/', views.exportar_excel_gastos, name='exportar_excel_gastos'),
    path('exportar-contabilidad/', views.exportar_contabilidad, name='exportar_contabilidad'),
    path('exportar-excel/facturas/', views.exportar_excel_facturas, name='exportar_excel_facturas'),

    # Gastos
    path('gastos/', views.lista_gastos, name='lista_gastos'),
    path('gastos/crear/', views.crear_gasto, name='crear_gasto'),
    path('gastos/<int:pk>/editar/', views.editar_gasto, name='editar_gasto'),
    path('gastos/<int:pk>/eliminar/', views.eliminar_gasto, name='eliminar_gasto'),

    # Papelera
    path('papelera/', views.papelera, name='papelera'),
    path('gastos/ocr/', views.escanear_ticket, name='escanear_ticket'),
    path('informe-trimestral/', views.informe_trimestral, name='informe_trimestral'),

    # Herramientas fiscales avanzadas
    path('estimador-fiscal/', views.estimador_fiscal, name='estimador_fiscal'),
    path('cashflow/', views.cashflow, name='cashflow'),
    path('libro-iva/', views.libro_iva, name='libro_iva'),
    path('libro-iva/csv/', views.libro_iva_csv, name='libro_iva_csv'),
    path('calendario-fiscal/', views.calendario_fiscal, name='calendario_fiscal'),

    # Conciliación bancaria
    path('conciliacion/', views.conciliacion, name='conciliacion'),
    path('conciliacion/limpiar/', views.limpiar_movimientos, name='limpiar_movimientos'),

    # Facturación recurrente
    path('recurrentes/', views.lista_recurrentes, name='lista_recurrentes'),
    path('recurrentes/crear/', views.crear_recurrente, name='crear_recurrente'),
    path('recurrentes/<int:pk>/toggle/', views.toggle_recurrente, name='toggle_recurrente'),
    path('recurrentes/generar/', views.generar_recurrentes_ahora, name='generar_recurrentes_ahora'),

    # Recordatorio de cobro
    path('facturas/<int:pk>/recordatorio/', views.enviar_recordatorio, name='enviar_recordatorio'),

    # Portal público del cliente y verificación de facturas (sin login)
    path('portal/<str:token>/', views.portal_cliente, name='portal_cliente'),
    path('portal/<str:token>/factura/<int:pk>/pdf/', views.portal_factura_pdf, name='portal_factura_pdf'),
    path('verificar/<str:token>/', views.verificar_factura, name='verificar_factura'),
]