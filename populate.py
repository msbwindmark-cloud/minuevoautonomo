#!/usr/bin/env python
"""
Script de Población de Datos de Prueba - Gestión Autónomos y Propietarios
"""

import os
import django
import random
from datetime import date, timedelta

os.chdir(r'C:\practicarVB\23112026\gestion_autonomos')
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from django.contrib.auth import get_user_model
from usuarios.models import Usuario
from facturacion.models import Factura, LineaFactura, Gasto, Cliente
from alquileres.models import Inmueble, Contrato
from subvenciones.models import Convocatoria, AlertaSubvencion

User = get_user_model()

print("=== POBLANDO USUARIOS ===")

# Superusuario
admin, created = Usuario.objects.get_or_create(
    username='admin@gestion.es',
    defaults={
        'email': 'admin@gestion.es',
        'first_name': 'Admin',
        'last_name': 'Gestion',
        'tipo_usuario': 'SUPER',
        'numero_colegiado': 'M-1234',
        'direccion_fiscal': 'C/Falsa 123, Madrid',
        'codigo_postal': '28001',
        'poblacion': 'Madrid',
        'provincia': 'Madrid',
        'pais': 'España',
        'activo_fiscal': True,
    }
)
if created:
    admin.set_password('AdminDemo123!')
    admin.save()
    print("  + Superusuario creado: admin@gestion.es")
else:
    print("  - Superusuario ya existía: admin@gestion.es")

# Users de prueba
for i in range(1, 4):
    username = f'usuario{i}@gestion.es'
    if not Usuario.objects.filter(username=username).exists():
        user = Usuario.objects.create_user(
            username=username,
            email=f'usuario{i}@gestion.es',
            password='Demo1234!',
            tipo_usuario='AUTONOMO',
        )
        user.first_name = random.choice(['Juan', 'Maria', 'Pedro', 'Laura'])
        user.last_name = random.choice(['Garcia', 'Martinez', 'Lopez', 'Fernandez'])
        user.numero_colegiado = f'COLEG-{random.randint(100, 9999)}'
        user.direccion_fiscal = f'C/Falsa {random.randint(1, 999)}, {random.choice(["Madrid","Barcelona","Sevilla"])}'
        user.codigo_postal = f'{random.randint(1000, 99999):05d}'
        user.poblacion = random.choice(['Madrid', 'Barcelona', 'Sevilla'])
        user.provincia = random.choice(['Madrid', 'Barcelona', 'Sevilla'])
        user.pais = 'España'
        user.activo_fiscal = random.choice([True, True, True, False])
        user.save()
        print(f"  + Usuario creado: {username}")
    else:
        print(f"  - Usuario ya existía: {username}")

# Usuario Propietario
propietario, created = Usuario.objects.get_or_create(
    username='propietario@gestion.es',
    defaults={
        'email': 'propietario@gestion.es',
        'first_name': 'Propietario',
        'last_name': 'Fiscal',
        'tipo_usuario': 'PROPIETARIO',
        'numero_colegiado': 'COLEG-5678',
        'direccion_fiscal': 'C/Real 456, Barcelona',
        'codigo_postal': '08001',
        'poblacion': 'Barcelona',
        'provincia': 'Barcelona',
        'pais': 'España',
        'activo_fiscal': True,
    }
)
if created:
    propietario.set_password('Demo1234!')
    propietario.save()
    print("  + Usuario Propietario creado: propietario@gestion.es")
else:
    print("  - Propietario ya existía")

print(f"  Total usuarios: {Usuario.objects.count()}\n")

# ==========================================
# Clientes (campos: nombre, nif_cif, email, direccion)
# ==========================================
print("=== POBLANDO CLIENTES ===")
cliente_data = [
    {'nombre': 'Autonomo SL', 'nif_cif': 'A-12345678', 'email': 'contacto@autoslonline.es', 'direccion': 'C/ Empresa 10, Madrid'},
    {'nombre': 'Maria Garcia', 'nif_cif': 'B-87654321', 'email': 'maria.garcia@email.es', 'direccion': 'C/Falsa 200, Sevilla'},
    {'nombre': 'Pedro Martinez', 'nif_cif': 'C-11223344', 'email': 'pmartinez@hosting.com', 'direccion': 'C/Real 350, Valencia'},
    {'nombre': 'Carlos S.L.', 'nif_cif': 'D-55667788', 'email': 'admin@carlos-sl.es', 'direccion': 'C/Delicias 50, Málaga'},
    {'nombre': 'Ana Fernandez', 'nif_cif': 'E-99887766', 'email': 'ana.f@gestionfiscal.es', 'direccion': 'C/Vera 15, Murcia'},
]

for c in cliente_data:
    cli, created = Cliente.objects.get_or_create(
        nif_cif=c['nif_cif'],
        defaults={
            'nombre': c['nombre'],
            'email': c['email'],
            'direccion': c['direccion'],
        }
    )
    if created:
        print(f"  + Cliente creado: {cli.nombre}")
    else:
        print(f"  - Cliente ya existía: {cli.nombre}")

print(f"  Total clientes: {Cliente.objects.count()}\n")

# ==========================================
# Facturas (campos: serie, numero, fecha_expedicion, fecha_operacion, cliente, estado, base_imponible, iva_total, irpf_total, total, hash_encadenado, creado_por)
# ==========================================
print("=== POBLANDO FACTURAS ===")
estados_factura = ['EMITIDA', 'PAGA', 'CANCELADA', 'ANULADA']

usuarios = list(Usuario.objects.filter(tipo_usuario__in=['AUTONOMO', 'PROPIETARO']))
clientes = list(Cliente.objects.all())

for i in range(1, 21):
    cliente = random.choice(clientes) if clientes else None
    usuario = random.choice(usuarios) if usuarios else None
    
    f_expedicion = date(random.randint(2024, 2025), random.randint(1, 12), random.randint(1, 28))
    fecha_op = f_expedicion + timedelta(days=random.randint(0, 30))
    
    estado = random.choices(estados_factura, weights=[40, 30, 15, 15])[0]
    
    total = round(random.uniform(100, 5000), 2)
    base_imponible = round(total * random.uniform(0.7, 0.9), 2)
    iva_total = round(base_imponible * 0.21, 2)
    irpf_total = round(base_imponible * random.uniform(0.07, 0.15), 2)
    
    factura = Factura.objects.create(
        serie=f'A-{random.randint(1, 99):03d}',
        numero=random.randint(1, 9999),
        fecha_expedicion=f_expedicion,
        fecha_operacion=fecha_op,
        cliente=cliente,
        estado=estado,
        base_imponible=base_imponible,
        iva_total=iva_total,
        irpf_total=irpf_total,
        total=total,
        hash_encadenado=f'hash_{random.randint(100000, 999999)}',
        creado_por=usuario,
    )
    
    # 2-5 líneas por factura
    num_lineas = random.randint(2, 5)
    for j in range(num_lineas):
        desc = f'Concepto {j+1}' if j < 3 else f'Artículo {j+1}'
        cantidad = random.randint(1, 50)
        precio = round(random.uniform(20, 200), 2)
        iva_l = round(precio * 0.21, 2)
        irpf_l = round(precio * random.uniform(0.07, 0.15), 2)
        
        LineaFactura.objects.create(
            factura=factura,
            descripcion=desc,
            cantidad=cantidad,
            precio_unitario=precio,
            iva=iva_l,
            irpf=irpf_l,
        )
    
    if i <= 5:
        print(f"  + Factura {factura.serie}-{factura.numero:04d} - {factura.estado} - {factura.total}€")

print(f"  Total facturas: {Factura.objects.count()}")
print(f"  Total líneas: {LineaFactura.objects.count()}\n")

# ==========================================
# Gastos (campos: proveedor, fecha, base_imponible, iva_deducible, categoria)
# ==========================================
print("=== POBLANDO GASTOS ===")
categorias = ['Comunicación', 'Material oficina', 'Transporte', 'Alquiler local', 'Software', 'Formación']

for i in range(1, 16):
    Gasto.objects.create(
        proveedor=f'Proveedor {random.randint(1, 15)}',
        fecha=date(random.randint(2024, 2025), random.randint(1, 12), random.randint(1, 28)),
        base_imponible=round(random.uniform(50, 1500), 2),
        iva_deducible=round(random.uniform(10, 300), 2),
        categoria=random.choice(categorias),
    )

print(f"  Total gastos: {Gasto.objects.count()}\n")

# ==========================================
# Inmuebles (campos: titulo, descripcion, tipo, direccion, codigo_postal, poblacion, provincia, superficie, precio_mes, activo)
# ==========================================
print("=== POBLANDO INMUEBLES ===")
from alquileres.models import Inmueble
inmueble_fields = [f.name for f in Inmueble._meta.get_fields()]
print(f"  Campos Inmueble: {inmueble_fields}")

for i in range(1, 6):
    Inmueble.objects.create(
        titulo=f'Inmueble {i}',
        descripcion=f'Descripción del inmueble número {i}.',
        tipo=random.choice(['Oficina', 'Local', 'Piso', 'Casa']),
        direccion=f'Calle {random.choice(["Menorca", "Ibiza", "Granada"])} {random.randint(1, 999)}',
        codigo_postal=f'{random.randint(10000, 99999)}',
        poblacion=random.choice(['Madrid', 'Barcelona', 'Sevilla']),
        provincia=random.choice(['Madrid', 'Barcelona', 'Sevilla']),
        superficie=random.randint(30, 500),
        precio_mes=round(random.uniform(200, 2000), 2),
        activo=random.choice([True, True, False]),
    )

print(f"  Total inmuebles: {Inmueble.objects.count()}\n")

# ==========================================
# Contratos (campos: inmueble, titular, fecha_inicio, fecha_fin, precio_contrato, deposito_garantia, estado)
# ==========================================
print("=== POBLANDO CONTRATOS ===")
from alquileres.models import Contrato
contrato_fields = [f.name for f in Contrato._meta.get_fields()]
print(f"  Campos Contrato: {contrato_fields}")

for i in range(1, 6):
    Inmueble_obj = random.choice(Inmueble.objects.all()) if Inmueble.objects.exists() else None
    titular = random.choice(usuarios) if usuarios else None
    
    fecha_inicio = date(random.randint(2023, 2024), random.randint(1, 12), random.randint(1, 28))
    fecha_fin = fecha_inicio + timedelta(days=random.randint(365, 1825))
    
    Contrato.objects.create(
        inmueble=Inmueble_obj,
        titular=titular,
        fecha_inicio=fecha_inicio,
        fecha_fin=fecha_fin,
        precio_contrato=round(random.uniform(300, 2500), 2),
        deposito_garantia=round(random.uniform(300, 3000), 2),
        estado=random.choice(['ACTIVO', 'VENCIDO', 'EN_TRAMITE']),
    )

print(f"  Total contratos: {Contrato.objects.count()}\n")

# ==========================================
# Convocatorias (campos: titulo, descripcion, entidad_Convocante, class_convocatoria, estado, fecha_publicacion, fecha_limite_solicitud, importe_total, requisitos)
# ==========================================
print("=== POBLANDO CONVOCATORIAS ===")
from subvenciones.models import Convocatoria
conv_fields = [f.name for f in Convocatoria._meta.get_fields()]
print(f"  Campos Convocatoria: {conv_fields}")

entidades = ['Agencia Tributaria', 'Consejería Hacienda', 'Institut Valencià Finançaments', 'Ministerio Trabajo']
tipos_subv = ['Ayuda', 'Subvención', 'Beca', 'Concierto']

for i in range(1, 5):
    Convocatoria.objects.create(
        titulo=f'Convocatoria {i}: {random.choice(entidades)}',
        descripcion=f'Descripción ayuda {i}',
        entidad_Convocante=random.choice(entidades),
        class_convocatoria=random.choice(tipos_subv),
        estado=random.choice(['ABIERTA', 'CERRADA', 'EN_PROCESO']),
        fecha_publicacion=date(random.randint(2024, 2025), random.randint(1, 12), random.randint(1, 28)),
        fecha_limite_solicitud=date(random.randint(2024, 2025), random.randint(1, 12), random.randint(1, 28)),
        importe_total=round(random.uniform(5000, 50000), 2),
        requisitos=f'Requisitos para ayuda {i}.',
    )

print(f"  Total convocatorias: {Convocatoria.objects.count()}\n")

# ==========================================
# Alertas Subvención (campos: usuario, convocatoria, titulo, descripcion, fecha_alerta, leida)
# ==========================================
print("=== POBLANDO ALERTAS SUBCVCIÓN ===")
from subvenciones.models import AlertaSubvencion

for i in range(1, 8):
    usuario = random.choice(usuarios) if usuarios else None
    convocatoria = random.choice(Convocatoria.objects.all()) if Convocatoria.objects.exists() else None
    
    AlertaSubvencion.objects.create(
        usuario=usuario,
        convocatoria=convocatoria,
        titulo=f'Alerta Subvención {i}',
        descripcion=f'Nueva subvención detectada {i}.',
        fecha_alerta=date(random.randint(2024, 2025), random.randint(1, 12), random.randint(1, 28)),
        leida=random.choice([True, False]),
    )

print(f"  Total alertas: {AlertaSubvencion.objects.count()}\n")

# ==========================================
# RESUMEN FINAL
# ==========================================
print("=" * 60)
print("RESUMEN DE DATOS POBLADOS")
print("=" * 60)
print(f"  Usuarios:        {Usuario.objects.count()}")
print(f"  Clientes:        {Cliente.objects.count()}")
print(f"  Facturas:        {Factura.objects.count()}")
print(f"  Líneas Factura:  {LineaFactura.objects.count()}")
print(f"  Gastos:          {Gasto.objects.count()}")
print(f"  Inmuebles:       {Inmueble.objects.count()}")
print(f"  Contratos:       {Contrato.objects.count()}")
print(f"  Convocatorias:   {Convocatoria.objects.count()}")
print(f"  Alertas:         {AlertaSubvencion.objects.count()}")
print("=" * 60)
print("Poblacion completada!")
print("=" * 60)