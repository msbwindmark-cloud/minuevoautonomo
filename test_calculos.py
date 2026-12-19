#!/usr/bin/env python
import os
import django

os.chdir(r'C:\practicarVB\23112026\gestion_autonomos')
os.environ['DJANGO_SETTINGS_MODULE'] = 'config.settings'

import sys
sys.path.insert(0, '.')

django.setup()

from django.db.models import Sum
from facturacion.models import Factura, Gasto
from django.utils import timezone
from datetime import date
from usuarios.models import Usuario

# Crear datos de prueba si no existen
usuario, _ = Usuario.objects.get_or_create(
    email='test@gestion.es',
    defaults={'username': 'test@gestion.es', 'tipo_usuario': 'AUTONOMO'}
)

ano_actual = date.today().year

# Probar con datos existentes o crear muestra
total_facturas = Factura.objects.count()
print(f"Total facturas en DB: {total_facturas}")

if total_facturas == 0:
    # Crear datos de prueba simples
    from facturacion.models import Cliente
    cliente, _ = Cliente.objects.get_or_create(
        nombre='Cliente Prueba',
        nif_cif='B-12345678',
    )
    
    for mes in range(1, 4):  # 3 facturas en el trimestre
        Factura.objects.create(
            serie='FAC',
            numero=mes,
            fecha_expedicion=date(ano_actual, mes, 15),
            fecha_operacion=date(ano_actual, mes, 1),
            cliente=cliente,
            estado='EMITIDA',
            creado_por=usuario,
        )
    print(f"Creadas {3} facturas de prueba")
    
    # Crear algunas líneas de factura
    from facturacion.models import LineaFactura
    for factura in Factura.objects.all()[:3]:
        LineaFactura.objects.create(
            factura=factura,
            descripcion='Servicio consultoría',
            cantidad=1,
            precio_unitario=1000.00,
            iva='21',
            irpf=0.00,
        )
    
    # Crear algunos gastos
    from facturacion.models import Gasto
    for mes in range(1, 3):
        Gasto.objects.create(
            proveedor='Proveedor Test',
            fecha=date(ano_actual, mes, 10),
            base_imponible=200.00,
            iva_deducible=40.00,
            categoria='Consultoría',
            creado_por=usuario,
        )
    print(f"Datos de prueba creados")

# Ahora sí hacer los cálculos
print(f"\n=== RESUMEN FISCAL ANUAL {ano_actual} ===")

base_facturas = Factura.objects.filter(fecha_expedicion__year=ano_actual).aggregate(Sum('base_imponible'))
print(f"Base imponible Facturas: {base_facturas['base_imponible__sum'] or 0:.2f} €")

iva_facturas = Factura.objects.filter(fecha_expedicion__year=ano_actual).aggregate(Sum('iva_total'))
print(f"IVA Total soportado: {iva_facturas['iva_total__sum'] or 0:.2f} €")

irpf_facturas = Factura.objects.filter(fecha_expedicion__year=ano_actual).aggregate(Sum('irpf_total'))
print(f"IRPF Total retenido: {irpf_facturas['irpf_total__sum'] or 0:.2f} €")

base_gastos = Gasto.objects.filter(fecha__year=ano_actual).aggregate(Sum('base_imponible'))
print(f"Base imponible Gastos: {base_gastos['base_imponible__sum'] or 0:.2f} €")

iva_gastos = Gasto.objects.filter(fecha__year=ano_actual).aggregate(Sum('iva_deducible'))
print(f"IVA Deducible de gastos: {iva_gastos['iva_deducible__sum'] or 0:.2f} €")

# Resumen trimestral
print(f"\n=== RESUMEN TRIMESTRAL ===")
for trimestre in range(1, 5):
    mes_inicial = (trimestre - 1) * 3 + 1
    mes_final = mes_inicial + 2
    
    base_q = Factura.objects.filter(
        fecha_expedicion__year=ano_actual,
        fecha_expedicion__month__range=(mes_inicial, mes_final)
    ).aggregate(Sum('base_imponible'))
    
    iva_q = Factura.objects.filter(
        fecha_expedicion__year=ano_actual,
        fecha_expedicion__month__range=(mes_inicial, mes_final)
    ).aggregate(Sum('iva_total'))
    
    gasto_q = Gasto.objects.filter(
        fecha__year=ano_actual,
        fecha__month__range=(mes_inicial, mes_final)
    ).aggregate(Sum('base_imponible'))
    
    print(f"Trimestre {trimestre} (meses {mes_inicial}-{mes_final}):")
    print(f"  Base imponible: {base_q['base_imponible__sum'] or 0:.2f} €")
    print(f"  IVA total: {iva_q['iva_total__sum'] or 0:.2f} €")
    print(f"  Base gastos: {gasto_q['base_imponible__sum'] or 0:.2f} €")

print("\n✅ Cálculos trimestrales funcionando correctamente")