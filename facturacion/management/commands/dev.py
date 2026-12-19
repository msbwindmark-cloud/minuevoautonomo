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
