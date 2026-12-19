from django.db import models
from django.utils import timezone
from usuarios.models import Usuario


ESTADO_CONVOCATORIA_CHOICES = [
    ('ABIERTA', 'Abierta'),
    ('CERRADA', 'Cerrada'),
    ('FINALIZADA', 'Finalizada'),
    ('ANULADA', 'Anulada'),
]


CLASS_CONVOCATORIA_CHOICES = [
    ('REFORMA', 'Reforma'),
    ('EQUIPAMIENTO', 'Equipamiento'),
    ('INNOVACION', 'Innovación'),
    ('SUBVENSION_DIRECTA', 'Subvención directa'),
    ('AYUDA_GESTION', 'Ayuda a la gestión'),
]


class Convocatoria(models.Model):
    """Convocatoria de subvenciones."""
    titulo = models.CharField(max_length=200, verbose_name='Título de la convocatoria')
    descripcion = models.TextField(blank=True, verbose_name='Descripción')
    entidad_Convocante = models.CharField(max_length=200, verbose_name='Entidad convocante')
    class_convocatoria = models.CharField(
        max_length=20, choices=CLASS_CONVOCATORIA_CHOICES, default='REFORMA',
        verbose_name='Clase de convocatoria'
    )
    estado = models.CharField(
        max_length=15, choices=ESTADO_CONVOCATORIA_CHOICES, default='ABIERTA',
        verbose_name='Estado'
    )
    fecha_publicacion = models.DateField(default=timezone.now, verbose_name='Fecha de publicación')
    fecha_limite_solicitud = models.DateField(verbose_name='Fecha límite solicitud')
    importe_total = models.DecimalField(
        max_digits=12, decimal_places=2, default=0, verbose_name='Importe total (€)'
    )
    requisitos = models.TextField(blank=True, verbose_name='Requisitos')
    creado_en = models.DateTimeField(auto_now_add=True, verbose_name='Creado en')
    actualizado_en = models.DateTimeField(auto_now=True, verbose_name='Actualizado en')
    borrado = models.BooleanField(default=False, verbose_name='En papelera')
    borrado_en = models.DateTimeField(null=True, blank=True, verbose_name='Borrado en')

    class Meta:
        verbose_name = 'Convocatoria'
        verbose_name_plural = 'Convocatorias'
        ordering = ['-fecha_publicacion']

    def __str__(self):
        return f'{self.titulo} ({self.get_estado_display()})'

    @property
    def esta_por_vencer(self):
        """¿Vence en los próximos 30 días?"""
        from datetime import timedelta
        from django.utils import timezone
        hoy = timezone.now().date()
        return hoy <= self.fecha_limite_solicitud <= hoy + timedelta(days=30)


class AlertaSubvencion(models.Model):
    """Alerta de seguimiento de subvenciones."""
    usuario = models.ForeignKey(
        Usuario, on_delete=models.CASCADE,
        related_name='alertas_subvencion', verbose_name='Usuario'
    )
    convocatoria = models.ForeignKey(
        Convocatoria, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='alertas',
        verbose_name='Convocatoria'
    )
    titulo = models.CharField(max_length=200, verbose_name='Título alerta')
    descripcion = models.TextField(verbose_name='Descripción')
    fecha_alerta = models.DateField(default=timezone.now, verbose_name='Fecha alerta')
    leida = models.BooleanField(default=False, verbose_name='Leída')
    creado_en = models.DateTimeField(auto_now_add=True, verbose_name='Creado en')

    class Meta:
        verbose_name = 'Alerta subvención'
        verbose_name_plural = 'Alertas subvención'
        ordering = ['-fecha_alerta']

    def __str__(self):
        return f'Alerta: {self.titulo} para {self.usuario.get_full_name()}'


class WhatsAppTemplate(models.Model):
    """Plantillas de mensajes WhatsApp para recordatorios y notificaciones."""
    nombre = models.CharField(max_length=100, verbose_name='Nombre de la plantilla')
    descripcion = models.TextField(verbose_name='Descripción')
    contenido = models.TextField(verbose_name='Contenido del mensaje')
    # Variables soportadas: {{nombre}}, {{apellido}}, {{factura}}, {{monto}}, {{fecha}},
    # {{contrato}}, {{vencimiento}}, {{entidad}}, {{enlace}})
    variables = models.JSONField(default=list, verbose_name='Variables soportadas')
    activa = models.BooleanField(default=True, verbose_name='Activa')
    fecha_creacion = models.DateTimeField(auto_now_add=True, verbose_name='Fecha de creación')
    fecha_ultimo_uso = models.DateTimeField(null=True, blank=True, verbose_name='Último uso')

    class Meta:
        verbose_name = 'Plantilla WhatsApp'
        verbose_name_plural = 'Plantillas WhatsApp'
        ordering = ['nombre']

    def __str__(self):
        return f'{self.nombre}'

    def formatear(self, **kwargs):
        """Formatea el contenido sustituyendo las variables por los valores proporcionados."""
        texto = self.contenido
        for clave, valor in kwargs.items():
            texto = texto.replace(f'{{{{{clave}}}}}', str(valor) if valor else '')
        return texto