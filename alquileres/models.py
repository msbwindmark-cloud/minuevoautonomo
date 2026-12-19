from django.db import models
from django.utils import timezone
from usuarios.models import Usuario


TIPO_INMUEBLE_CHOICES = [
    ('PISO', 'Piso'),
    ('Casa', 'Casa'),
    ('LOCAL', 'Local comercial'),
    ('NAVE', 'Nave industrial'),
    ('OTRO', 'Otro'),
]

ESTADO_CONTRATO_CHOICES = [
    ('ACTIVO', 'Activo'),
    ('VENCIDO', 'Vencido'),
    ('FINALIZADO', 'Finalizado'),
    ('CANCELADO', 'Cancelado'),
]


class Inmueble(models.Model):
    """Inmueble en alquiler."""
    titulo = models.CharField(max_length=200, verbose_name='Título / Dirección')
    descripcion = models.TextField(blank=True, verbose_name='Descripción')
    tipo = models.CharField(
        max_length=10, choices=TIPO_INMUEBLE_CHOICES, default='PISO',
        verbose_name='Tipo'
    )
    direccion = models.CharField(max_length=200, verbose_name='Dirección')
    codigo_postal = models.CharField(max_length=5, blank=True, verbose_name='Código postal')
    poblacion = models.CharField(max_length=100, blank=True, verbose_name='Ciudad')
    provincia = models.CharField(max_length=100, blank=True, verbose_name='Provincia')
    superficie = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True,
        verbose_name='Superficie (m²)'
    )
    precio_mes = models.DecimalField(
        max_digits=12, decimal_places=2, verbose_name='Precio mensual (€)'
    )
    fecha_alta = models.DateField(default=timezone.now, verbose_name='Fecha de alta')
    activo = models.BooleanField(default=True, verbose_name='Activo')
    borrado = models.BooleanField(default=False, verbose_name='En papelera')
    borrado_en = models.DateTimeField(null=True, blank=True, verbose_name='Borrado en')

    class Meta:
        verbose_name = 'Inmueble'
        verbose_name_plural = 'Inmuebles'
        ordering = ['-fecha_alta']

    def __str__(self):
        return f'{self.titulo} - {self.precio_mes} €/mes'


class Contrato(models.Model):
    """Contrato de alquiler."""
    inmueble = models.ForeignKey(
        Inmueble, on_delete=models.PROTECT,
        related_name='contratos', verbose_name='Inmueble'
    )
    titular = models.ForeignKey(
        Usuario, on_delete=models.PROTECT,
        related_name='contratos', verbose_name='Titular'
    )
    fecha_inicio = models.DateField(verbose_name='Fecha de inicio')
    fecha_fin = models.DateField(verbose_name='Fecha de fin')
    precio_contrato = models.DecimalField(
        max_digits=12, decimal_places=2, verbose_name='Precio del contrato (€)'
    )
    deposito_garantia = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True,
        verbose_name='Depósito garantía (€)'
    )
    estado = models.CharField(
        max_length=10, choices=ESTADO_CONTRATO_CHOICES, default='ACTIVO',
        verbose_name='Estado'
    )
    fecha_creacion = models.DateTimeField(auto_now_add=True, verbose_name='Fecha de creación')
    fecha_actualizacion = models.DateTimeField(auto_now=True, verbose_name='Fecha de actualización')

    borrado = models.BooleanField(default=False, verbose_name='En papelera')
    borrado_en = models.DateTimeField(null=True, blank=True, verbose_name='Borrado en')

    class Meta:
        verbose_name = 'Contrato'
        verbose_name_plural = 'Contratos'
        ordering = ['-fecha_inicio']

    def __str__(self):
        return f'Contrato {self.inmueble.titulo} - {self.get_estado_display()}'

    @property
    def dias_restantes(self):
        """Días restante hasta el fin del contrato."""
        from django.utils import timezone
        hoy = timezone.now().date()
        if self.fecha_fin and hoy < self.fecha_fin:
            return (self.fecha_fin - hoy).days
        return 0

    @property
    def esta_por_vencer(self):
        """¿Vence en los próximos 30 días?"""
        from datetime import timedelta
        from django.utils import timezone
        hoy = timezone.now().date()
        return self.fecha_fin and hoy < self.fecha_fin <= hoy + timedelta(days=30)