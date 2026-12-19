from django.db import models
from django.contrib.auth.models import AbstractUser
from django.utils import timezone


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
    objetivo_mensual = models.DecimalField(
        max_digits=10, decimal_places=2, default=0, verbose_name='Objetivo mensual (EUR)'
    )
    doble_factor_activo = models.BooleanField(default=False, verbose_name='2FA por email (solo superusuario)')
    otp_codigo = models.CharField(max_length=6, blank=True, verbose_name='C?digo OTP')
    otp_expira = models.DateTimeField(null=True, blank=True, verbose_name='OTP expira')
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
            creado_por=self,
            estado='EMITIDA',
            fecha_expedicion__gte=hoy,
            fecha_expedicion__lte=limite,
        ).order_by('fecha_expedicion')[:5]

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
            titular=self,
            estado='ACTIVO',
            fecha_fin__gte=hoy,
            fecha_fin__lte=limite,
        ).order_by('fecha_fin')[:5]

    @property
    def riesgo_cobro(self):
        """Riesgo de impago basado en historial de cobros."""
        from facturacion.models import Factura

        # Contar facturas emitidas vs total
        total = Factura.objects.filter(creado_por=self).count()
        if total == 0:
            return 'Sin datos'

        vencidas = Factura.objects.filter(
            creado_por=self, estado='EMITIDA'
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
        from django.utils import timezone

        # Facturas pagadas: estimación de días desde la expedición hasta hoy
        # (no se guarda la fecha real de pago en el modelo)
        facturas = Factura.objects.filter(creado_por=self, estado='PAGA')
        hoy = timezone.now().date()
        dias = [
            (hoy - f.fecha_expedicion).days
            for f in facturas
            if f.fecha_expedicion
        ]

        if not dias:
            return 'Sin historial'
        return f'{round(sum(dias) / len(dias))} días'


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
        ('LOGIN', 'Inicio de sesión'),
        ('LOGOUT', 'Cierre de sesión'),
        ('ENVIO', 'Envío'),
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


class SolicitudAlta(models.Model):
    """Petición pública de alta de usuario, revisada por un superusuario."""
    ESTADO_CHOICES = [
        ('PENDIENTE', 'Pendiente'),
        ('APROBADA', 'Aprobada'),
        ('RECHAZADA', 'Rechazada'),
    ]

    nombre = models.CharField(max_length=100, verbose_name='Nombre')
    apellidos = models.CharField(max_length=150, blank=True, verbose_name='Apellidos')
    email = models.EmailField(unique=True, verbose_name='Email')
    telefono = models.CharField(max_length=20, blank=True, verbose_name='Teléfono')
    mensaje = models.TextField(blank=True, verbose_name='Motivo / mensaje')
    estado = models.CharField(
        max_length=10, choices=ESTADO_CHOICES, default='PENDIENTE',
        verbose_name='Estado'
    )
    creado_en = models.DateTimeField(auto_now_add=True, verbose_name='Creado en')
    revisado_en = models.DateTimeField(null=True, blank=True, verbose_name='Revisado en')
    revisado_por = models.ForeignKey(
        Usuario, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='solicitudes_revisadas', verbose_name='Revisado por'
    )

    class Meta:
        verbose_name = 'Solicitud de alta'
        verbose_name_plural = 'Solicitudes de alta'
        ordering = ['-creado_en']

    def __str__(self):
        return f'{self.nombre} {self.apellidos} ({self.email}) - {self.get_estado_display()}'


class EmailLog(models.Model):
    """Registro de emails enviados por la aplicación."""

    TIPO_CHOICES = [
        ('COBRO', 'Cobro'),
        ('RECORDATORIO', 'Recordatorio'),
        ('RESUMEN', 'Resumen semanal'),
        ('COPIA', 'Copia de seguridad'),
        ('SOLICITUD', 'Solicitud de alta'),
        ('OTRO', 'Otro'),
    ]
    ESTADO_CHOICES = [
        ('OK', 'Enviado'),
        ('ERROR', 'Error'),
    ]

    fecha_hora = models.DateTimeField(auto_now_add=True)
    tipo = models.CharField(max_length=20, choices=TIPO_CHOICES, default='OTRO')
    destinatarios = models.TextField()
    asunto = models.CharField(max_length=255)
    estado = models.CharField(max_length=10, choices=ESTADO_CHOICES, default='OK')
    error = models.TextField(blank=True)
    usuario = models.ForeignKey(
        Usuario, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='emails_enviados'
    )

    class Meta:
        verbose_name = 'Email enviado'
        verbose_name_plural = 'Emails enviados'
        ordering = ['-fecha_hora']

    def __str__(self):
        return f'[{self.get_tipo_display()}] {self.asunto} -> {self.destinatarios}'


class Notificacion(models.Model):
    """Notificación guardada para un usuario."""

    TIPO_CHOICES = [
        ('factura', 'Factura'),
        ('contrato', 'Contrato'),
        ('subvencion', 'Subvención'),
        ('alerta', 'Alerta'),
        ('sistema', 'Sistema'),
    ]
    URGENCIA_CHOICES = [
        ('danger', 'Urgente'),
        ('warning', 'Aviso'),
        ('info', 'Información'),
    ]

    usuario = models.ForeignKey(Usuario, on_delete=models.CASCADE, related_name='notificaciones')
    tipo = models.CharField(max_length=20, choices=TIPO_CHOICES, default='sistema')
    urgencia = models.CharField(max_length=10, choices=URGENCIA_CHOICES, default='info')
    mensaje = models.CharField(max_length=255)
    url = models.CharField(max_length=255, blank=True)
    fecha = models.DateField(default=timezone.localdate)
    leida = models.BooleanField(default=False)
    clave = models.CharField(max_length=120, blank=True, db_index=True)
    creada_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Notificación'
        verbose_name_plural = 'Notificaciones'
        ordering = ['leida', '-fecha', '-creada_en']

    def __str__(self):
        return self.mensaje