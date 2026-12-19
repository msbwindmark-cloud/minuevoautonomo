from django.core.management.base import BaseCommand

from facturacion.views import generar_facturas_recurrentes


class Command(BaseCommand):
    help = 'Genera las facturas de las plantillas recurrentes que ya tocan'

    def handle(self, *args, **opciones):
        generadas = generar_facturas_recurrentes()
        if generadas:
            for factura in generadas:
                self.stdout.write(f'  - {factura.numero_completo} -> {factura.cliente.nombre} ({factura.total} EUR)')
            self.stdout.write(self.style.SUCCESS(f'Facturas generadas: {len(generadas)}'))
        else:
            self.stdout.write('No hay facturas recurrentes pendientes.')
