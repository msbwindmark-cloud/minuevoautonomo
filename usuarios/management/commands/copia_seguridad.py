from django.core.management.base import BaseCommand

from usuarios.views import enviar_copia_seguridad


class Command(BaseCommand):
    help = 'Envía una copia comprimida de la base de datos a los destinatarios configurados'

    def handle(self, *args, **opciones):
        destinatarios = enviar_copia_seguridad()
        if destinatarios:
            self.stdout.write(self.style.SUCCESS(f'Copia enviada a: {", ".join(destinatarios)}'))
        else:
            self.stdout.write('No hay destinatarios activos: añádelos en Copias de seguridad.')
