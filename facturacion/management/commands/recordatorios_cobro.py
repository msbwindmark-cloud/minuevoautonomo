from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import BaseCommand
from django.utils import timezone

from facturacion.models import Factura


class Command(BaseCommand):
    help = 'Envía recordatorios de cobro por email de facturas emitidas vencidas'

    def add_arguments(self, parser):
        parser.add_argument('--dias', type=int, default=30, help='Días desde la emisión para considerarla vencida')
        parser.add_argument('--simular', action='store_true', help='Muestra qué se enviaría sin enviar nada')

    def handle(self, *args, **opciones):
        hoy = timezone.now().date()
        limite = hoy - timedelta(days=opciones['dias'])
        enviados = 0

        facturas = Factura.objects.filter(
            estado='EMITIDA', fecha_expedicion__lte=limite
        ).select_related('cliente')

        for factura in facturas:
            if not factura.cliente.email:
                continue
            # No repetir recordatorio si ya se envió uno hace menos de 7 días
            if factura.ultimo_recordatorio and factura.ultimo_recordatorio.date() > hoy - timedelta(days=7):
                continue

            datos = factura.generar_contenido_email_cobro()
            if opciones['simular']:
                self.stdout.write(f'[simulacion] {factura.numero_completo} -> {factura.cliente.email}')
                continue

            send_mail(
                datos['asunto'],
                datos['contenido'],
                settings.DEFAULT_FROM_EMAIL,
                [factura.cliente.email],
                fail_silently=True,
            )
            factura.ultimo_recordatorio = timezone.now()
            factura.save(update_fields=['ultimo_recordatorio'])
            enviados += 1
            self.stdout.write(f'  - Enviado {factura.numero_completo} -> {factura.cliente.email}')

        self.stdout.write(self.style.SUCCESS(f'Recordatorios enviados: {enviados}'))
