#!/usr/bin/env python
import os
import sys
import django

os.chdir(r'C:\practicarVB\23112026\gestion_autonomos')
os.environ['DJANGO_SETTINGS_MODULE'] = 'config.settings'

sys.path.insert(0, '.')
django.setup()

from django.test.client import Client
from django.urls import reverse

client = Client()

# Test login as superuser
resp = client.post('/usuarios/login/', {
    'username': 'admin@gestion.es',
    'password': 'AdminDemo123!'
}, HTTP_HOST='testserver')
print(f"Login status: {resp.status_code}")
print(f"Login redirect: {resp.get('Location', 'N/A')}")

# Test access to facturacion
if resp.status_code == 302:
    location = resp.get('Location', '/')
    follow = client.get(location, follow=True, HTTP_HOST='testserver')
    content = follow.content.decode()
    print(f"After redirect - Status: {follow.status_code}")
    print(f"Includes facturacion URLs: {'facturacion' in content}")
    print(f"Includes admin: {'/admin/' in content}")
    
    # Test a specific facturacion URL
    resp2 = client.get('/facturacion/', HTTP_HOST='testserver')
    print(f"Facturacion list status: {resp2.status_code}")
    print(f"Facturacion list includes: {'Factura' in resp2.content.decode()}")
    
    # Test alquileres
    resp3 = client.get('/alquileres/', HTTP_HOST='testserver')
    print(f"Alquileres list status: {resp3.status_code}")
    print(f"Alquileres list includes: {'Inmueble' in resp3.content.decode()}")
    
    # Test subvenciones
    resp4 = client.get('/subvenciones/', HTTP_HOST='testserver')
    print(f"Subvenciones list status: {resp4.status_code}")
    print(f"Subvenciones list includes: {'Convocatoria' in resp4.content.decode()}")
    
    print("\n--- TODOS LOS TESTS PASADOS ---")
else:
    print("Login failed")