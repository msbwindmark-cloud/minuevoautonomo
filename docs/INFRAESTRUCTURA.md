# Infraestructura reutilizable: LiveReload, WhiteNoise y copia de seguridad por email

Guía para replicar esta configuración en futuras aplicaciones Django.
Proyecto de referencia: Gestión Autónomos (Django 6, Windows PowerShell).

---

## 1. LiveReload (recarga automática del navegador en localhost)

### Instalación
```powershell
.\venv\Scripts\pip.exe install django-livereload-server
```

### Configuración en `settings.py`
```python
if DEBUG:
    # Debe ir ANTES de django.contrib.staticfiles para que su runserver gane
    INSTALLED_APPS.insert(0, 'livereload')
    MIDDLEWARE.append('livereload.middleware.LiveReloadScript')
    # El puerto por defecto (35729) lo puede ocupar otro programa (Sublime Text, etc.)
    LIVERELOAD_PORT = 35730
```

### El comando `dev` (un solo comando para todo)
Crear `facturacion/management/commands/dev.py` (o en cualquier app):
```python
"""Arranca Django + LiveReload en un solo comando para desarrollo local."""
import os
import threading

from django.core.management import call_command
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = 'Django runserver + LiveReload en un solo comando (solo localhost)'

    def add_arguments(self, parser):
        parser.add_argument('addrport', nargs='?', default='127.0.0.1:8000')

    def handle(self, *args, **opciones):
        # El autoreloader re-ejecuta este comando en un proceso hijo:
        # el servidor LiveReload solo se arranca en el proceso padre,
        # que sobrevive a las recargas.
        if os.environ.get('RUN_MAIN') != 'true':
            threading.Thread(
                target=lambda: call_command('livereload'),
                daemon=True,
            ).start()
        call_command('runserver', opciones['addrport'])
```

### Uso
```powershell
.\venv\Scripts\python.exe manage.py dev
```
Deja la pestaña del navegador abierta: al guardar un template/CSS/PY se refresca sola.
`manage.py runserver` normal no lleva LiveReload (y muestra un aviso inofensivo).
El puerto `35729` era el por defecto; se cambió a `35730` porque Sublime Text lo ocupaba
(el síntoma era `LiveReload exception: HTTP Error 405`).

---

## 2. WhiteNoise (servir estáticos en producción, p. ej. PythonAnywhere)

### Instalación
```powershell
.\venv\Scripts\pip.exe install whitenoise
```

### Configuración en `settings.py`
```python
MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',   # justo después de Security
    ...
]

STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'

STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'whitenoise.storage.CompressedStaticFilesStorage'},
}
```

### Al desplegar (PythonAnywhere)
1. `.env` del servidor con `DEBUG=False`.
2. Ejecutar `python manage.py collectstatic` (copia todo a `staticfiles/` comprimido).
3. Configurar el WSGI de Django apuntando a `config.wsgi`.
4. LiveReload no se activa en producción (solo con `DEBUG=True`).

---

## 3. Copia de seguridad por email (BD comprimida en ZIP)

### Modelo de destinatarios (`usuarios/models.py`)
```python
class DestinatarioCopia(models.Model):
    """Email que recibe las copias de seguridad de la base de datos."""
    email = models.EmailField(unique=True, verbose_name='Email')
    activo = models.BooleanField(default=True, verbose_name='Activo')
    creado_en = models.DateTimeField(auto_now_add=True, verbose_name='Creado en')

    class Meta:
        verbose_name = 'Destinatario de copia'
        verbose_name_plural = 'Destinatarios de copia'
        ordering = ['email']

    def __str__(self):
        return self.email
```

### Lógica de envío (`usuarios/views.py`)
```python
def crear_zip_bd():
    """Comprime la base de datos SQLite en memoria y devuelve los bytes."""
    import io
    import os
    import zipfile
    from django.conf import settings

    ruta_bd = str(settings.DATABASES['default']['NAME'])
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archivo_zip:
        archivo_zip.write(ruta_bd, arcname=os.path.basename(ruta_bd))
    return buffer.getvalue()


def enviar_copia_seguridad(destinatarios=None):
    """Envía la BD comprimida por email. Devuelve la lista de destinatarios usados."""
    from django.conf import settings
    from django.core.mail import EmailMessage
    from .models import DestinatarioCopia

    if destinatarios is None:
        destinatarios = list(
            DestinatarioCopia.objects.filter(activo=True).values_list('email', flat=True)
        )
    if not destinatarios:
        return []

    sello = timezone.localtime().strftime('%Y%m%d_%H%M%S')
    email = EmailMessage(
        subject=f'Copia de seguridad · {sello}',
        body='Adjunto la copia comprimida de la base de datos. Guárdala en un lugar seguro.',
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=destinatarios,
    )
    email.attach(f'copia_seguridad_{sello}.zip', crear_zip_bd(), 'application/zip')
    email.send(fail_silently=False)
    return destinatarios
```

Puntos clave:
- El ZIP se crea **en memoria** (`io.BytesIO`), sin tocar disco.
- `EmailMessage.attach(nombre, bytes, mimetype)` adjunta el ZIP.
- Solo se envía si hay destinatarios activos.

### Vista y comando
- Vista `/copias-seguridad/` (solo superusuario): enviar ahora, añadir/quitar emails.
- Comando para programarlo (cron / Programador de tareas):
```powershell
.\venv\Scripts\python.exe manage.py copia_seguridad
```
```python
# usuarios/management/commands/copia_seguridad.py
from django.core.management.base import BaseCommand
from usuarios.views import enviar_copia_seguridad


class Command(BaseCommand):
    help = 'Envía una copia comprimida de la base de datos a los destinatarios configurados'

    def handle(self, *args, **opciones):
        destinatarios = enviar_copia_seguridad()
        if destinatarios:
            self.stdout.write(self.style.SUCCESS(f'Copia enviada a: {", ".join(destinatarios)}'))
        else:
            self.stdout.write('No hay destinatarios activos.')
```

### Añadir más destinatarios
- Desde `/copias-seguridad/`, o
- Desde `/admin/` ? Destinatarios de copia (registrados en `usuarios/admin.py`).

---

## 4. Detalles que ahorran horas (gotchas)

- **PowerShell 5.1**: no existen `&&`, `&` al final de línea, `head` ni `tail`.
- **Comillas anidadas** en `python -c "..."` rompen el comando: usa un script `.py` temporal.
- **Django lee el `.env` una sola vez al arrancar**: tras cambiarlo, reinicia el servidor.
- `load_dotenv(BASE_DIR / '.env', override=True)` para que el `.env` del proyecto
  mande sobre variables del sistema Windows.
- Al matar procesos: `taskkill /F /IM python.exe` (detiene también el servidor).
