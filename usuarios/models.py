from django.db import models
from django.contrib.auth.models import AbstractUser


class Usuario(AbstractUser):
    """Usuario personalizado con información fiscal."""
    TIPO_USUARIO_CHOICES = [
        ('SUPER', 'Superusuario'),
        ('AUTONOMO', 'Autónomo'),
        ('PROPIETARIO', 'Propietario'),
    ]

    tipo_usuario = models.CharField(
        max_length=15, choices=TIPO_USUARIO_CHOICES, default='AUTONOMO',
        verbose_name='Tipo de usuario'
    )
    numero_colegiado = models.CharField(
        max_length=20, blank=True, verbose_name='Número de colegio/Asociación'
    )
    direccion_fiscal = models.CharField(
        max_length=200, blank=True, verbose_name='Dirección fiscal'
    )
    codigo_postal = models.CharField(
        max_length=5, blank=True, verbose_name='Código postal'
    )
    poblacion = models.CharField(
        max_length=100, blank=True, verbose_name='Ciudad/Población'
    )
    provincia = models.CharField(
        max_length=100, blank=True, verbose_name='Provincia'
    )
    pais = models.CharField(
        max_length=100, default='España', verbose_name='País'
    )
    activo_fiscal = models.BooleanField(
        default=True, verbose_name='Activo fiscal'
    )
    fecha_ultima_act_fiscal = models.DateField(
        null=True, blank=True, verbose_name='Fecha última actualización fiscal'
    )

    class Meta:
        verbose_name = 'Usuario'
        verbose_name_plural = 'Usuarios'
        ordering = ['first_name', 'last_name']

    def __str__(self):
        return f'{self.get_full_name() or self.username} ({self.tipo_usuario})'

    @property
    def es_superusuario(self):
        return self.is_superuser or self.tipo_usuario == 'SUPER'

    @property
    def es_autonomo(self):
        return self.tipo_usuario == 'AUTONOMO'

    @property
    def es_propietario(self):
        return self.tipo_usuario == 'PROPIETARIO'

    # ============================================================
    # MÉTODOS PREDICTIVOS DE VENCIMIENTO
    # ============================================================

    @property
    def facturas_vencidas_inminentes(self):
        """Facturas emitidas que vencen en los próximos 7 días."""
        from facturacion.models import Factura
        from django.db.models import Q
        from django.utils import timezone
        from datetime import timedelta

        hoy = timezone.now().date()
        limite = hoy + timedelta(days=7)
        return Factura.objects.filter(
            cliente__creado_por=self,
            estado='EMITIDA',
            fecha_expedicion__lte=limite,
        ).extra(
            select={'dias': 'DATEDIFF(fecha_operacion, hoy)'},
        ).filter(dias__gte=0).order_by('dias')[:5]

    @property
    def contratos_vencidos_inminentes(self):
        """Contratos que vencen en los próximos 30 días (solo para propietarios)."""
        if not self.es_propietario:
            return []
        from alquileres.models import Contrato
        from django.utils import timezone
        from datetime import timedelta

        hoy = timezone.now().date()
        limite = hoy + timedelta(days=30)
        return Contrato.objects.filter(
            propietario=self,
            estado='ACTIVO',
            fecha_fin__lte=limite,
        ).order_by('fecha_fin')[:5]

    @property
    def riesgo_cobro(self):
        """Riesgo de impago basado en historial de cobros."""
        from facturacion.models import Factura
        from django.db.models import Count, IntegerField
        from django.db.models.expressions import RawExpression

        # Contar facturas vencidas vs total
        total = Factura.objects.filter(cliente__creado_por=self).count()
        if total == 0:
            return 'Sin datos'

        vencidas = Factura.objects.filter(
            cliente__creado_por=self, estado='EMITIDA'
        ).count()

        # Ratio simple: % de facturas no pagadas
        ratio = (vencidas * 100) / total
        if ratio < 20:
            return 'Bajo ✅'
        elif ratio < 50:
            return 'Medio ⚠️'
        else:
            return 'Alto ❌'

    @property
    def promedio_dias_cobro(self):
        """Promedio de días que tardan los clientes en pagar."""
        from facturacion.models import Factura
        from django.db.models import Avg, F, ExpressionWrapper
        from django.db.models.fields import DateField

        # Facturas que pasaron de EMITIDA a PAGA
        facturas = Factura.objects.filter(
            cliente__creado_por=self, estado='PAGA'
        )

        if not facturas.exists():
            return 'Sin historial'

        # Calcular días desde expedición hasta... (usamos una estimación)
        # En un caso real, necesitaríamos la fecha de pago real
        dias = facturas.annotate(
            dias_calculados=ExpressionWrapper(
                F('fecha_expedicion') - Value(timezone.now().date()),
                output_field=DateField(),
            )
        )
        avg_dias = dias.aggregate(promedio=Avg('dias_calculados'))
        promedio = avg_dias['promedio']
        if promedio:
            return f'{promedio.days} días' if promedio.dias else 'N/A'
        return 'Sin calcular'


# ============================================================
# MODELO DE AUDITORÍA COMPLETA
# ============================================================

class AuditLog(models.Model):
    """
    Modelo que registra auditoría completa campo-a-campo.
    Registra: quién, cuándo, qué campo, valor viejo, valor nuevo, acción.
    """
    ACCION_CHOICES = [
        ('ADD', 'Creación'),
        ('CHANGE', 'Modificación'),
        ('DELETE', 'Eliminación'),
    ]

    usuario = models.ForeignKey(
        Usuario, on_delete=models.SET_NULL, null=True, blank=True,
        verbose_name='Usuario que realizó la acción'
    )
    fecha_hora = models.DateTimeField(auto_now_add=True, verbose_name='Fecha y hora')
    modelo_afectado = models.CharField(max_length=100, verbose_name='Modelo afectado')
    registro_id = models.PositiveIntegerField(verbose_name='ID del registro')
    campo_cambiado = models.CharField(max_length=100, blank=True, verbose_name='Campo cambiado')
    valor_anterior = models.TextField(blank=True, verbose_name='Valor anterior')
    valor_nuevo = models.TextField(blank=True, verbose_name='Valor nuevo')
    accion = models.CharField(max_length=10, choices=ACCION_CHOICES, default='CHANGE', verbose_name='Tipo de acción')

    class Meta:
        verbose_name = 'Registro de Auditoría'
        verbose_name_plural = 'Registros de Auditoría'
        ordering = ['-fecha_hora']
        indexes = [
            models.Index(fields=['modelo_afectado', 'registro_id', 'fecha_hora']),
        ]

    def __str__(self):
        return f'{self.get_accion_display()} en {self.modelo_afectado} ID:{self.registro_id} por {self.usuario}'

    class Meta:
        app_label = 'usuarios'