from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.core.mail import EmailMessage
from django.core.management.base import BaseCommand
from django.utils import timezone

from alquileres.models import Contrato
from facturacion.models import Factura, Gasto
from subvenciones.models import Convocatoria
from usuarios.models import Usuario


class Command(BaseCommand):
    help = 'Envía un resumen semanal por email a los superusuarios.'

    def handle(self, *args, **options):
        hoy = timezone.now().date()
        hace_7 = hoy - timedelta(days=7)

        facturas_pagadas = Factura.objects.filter(estado='PAGA', fecha_expedicion__gte=hace_7)
        facturas_pendientes = Factura.objects.filter(estado='EMITIDA')
        gastos_semana = Gasto.objects.filter(fecha__gte=hace_7)
        convocatorias = Convocatoria.objects.filter(
            fecha_limite_solicitud__gte=hoy, fecha_limite_solicitud__lte=hoy + timedelta(days=30)
        ).exclude(estado__in=['FINALIZADA', 'ANULADA'])
        contratos = Contrato.objects.filter(estado='ACTIVO', fecha_fin__gte=hoy, fecha_fin__lte=hoy + timedelta(days=30))

        cobrado = sum((f.total for f in facturas_pagadas), Decimal('0'))
        pendiente = sum((f.total for f in facturas_pendientes), Decimal('0'))
        gastos = sum((g.base_imponible for g in gastos_semana), Decimal('0'))

        lineas = [
            f'Resumen semanal ({hace_7.strftime("%d/%m/%Y")} - {hoy.strftime("%d/%m/%Y")})',
            '',
            f'Cobrado esta semana: {cobrado:.2f} EUR ({facturas_pagadas.count()} facturas)',
            f'Pendiente de cobro: {pendiente:.2f} EUR ({facturas_pendientes.count()} facturas)',
            f'Gastos registrados esta semana: {gastos:.2f} EUR ({gastos_semana.count()} gastos)',
            '',
            f'Convocatorias que vencen en 30 dias: {convocatorias.count()}',
        ]
        for c in convocatorias[:10]:
            lineas.append(f' - {c.titulo} (hasta {c.fecha_limite_solicitud.strftime("%d/%m/%Y")})')

        lineas.append('')
        lineas.append(f'Contratos que vencen en 30 dias: {contratos.count()}')
        for c in contratos[:10]:
            lineas.append(f' - {c.inmueble.titulo} (hasta {c.fecha_fin.strftime("%d/%m/%Y")})')

        cuerpo = '\n'.join(lineas)
        destinatarios = list(
            Usuario.objects.filter(is_superuser=True).exclude(email='').values_list('email', flat=True)
        )
        if not destinatarios:
            self.stdout.write(self.style.WARNING('No hay superusuarios con email.'))
            return

        asunto = f'Resumen semanal Gestion Autonomos ({hoy.strftime("%d/%m/%Y")})'
        try:
            EmailMessage(
                subject=asunto,
                body=cuerpo,
                from_email=settings.DEFAULT_FROM_EMAIL,
                to=destinatarios,
            ).send(fail_silently=False)
            try:
                from usuarios.email_log import registrar_email
                registrar_email(tipo='RESUMEN', destinatarios=destinatarios, asunto=asunto, estado='OK')
            except Exception:
                pass
            self.stdout.write(self.style.SUCCESS(f'Resumen enviado a {", ".join(destinatarios)}'))
        except Exception as error:
            try:
                from usuarios.email_log import registrar_email
                registrar_email(tipo='RESUMEN', destinatarios=destinatarios, asunto=asunto, estado='ERROR', error=str(error))
            except Exception:
                pass
            raise
