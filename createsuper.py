import django
import os
os.environ['DJANGO_SETTINGS_MODULE'] = 'config.settings'

import sys
sys.path.insert(0, r'C:\practicarVB\23112026\gestion_autonomos')

django.setup()

from django.contrib.auth import get_user_model
User = get_user_model()

# Create superuser
User.objects.create_superuser('admin@gestion.es', 'admin@gestion.es', 'AdminDemo123!', tipo_usuario='SUPER')
print('Superuser creado exitosamente: admin@gestion.es')

# Create demo users
from usuarios.models import Usuario
demo_password = 'Demo1234!'
for i, email in enumerate(['usuario1@gestion.es', 'usuario2@gestion.es', 'usuario3@gestion.es'], 1):
    user, created = User.objects.get_or_create(
        email=email,
        defaults={
            'username': email,
            'first_name': f'Usuario',
            'last_name': f'{i}',
            'tipo_usuario': 'AUTONOMO',
        }
    )
    if created:
        user.set_password(demo_password)
        user.save()
        print(f'Usuario de prueba creado: {email}')
    else:
        print(f'El usuario ya existe: {email}')

print('¡Listo!')