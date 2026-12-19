import secrets

from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone
from usuarios.models import Usuario


def generar_token():
    """Token aleatorio para enlaces públicos (portal cliente, verificación QR)."""
    return secrets.token_urlsafe(16)


TIPO_IVA_CHOICES = [
    ('21', '21% (General)'),
    ('10', '10% (Reducido)'),
    ('4', '4% (Superreducido)'),
    ('0', '0% (Exento)'),
]

ESTADO_FACTURA_CHOICES = [
    ('BORRADOR', 'Borrador'),
    ('EMITIDA', 'Emitida'),
    ('PAGADA', 'Pagada'),
    ('RECTIFICATIVA', 'Rectificativa'),
]

TIPO_CLIENTE_CHOICES = [
    ('CLIENTE', 'Cliente'),
    ('PROVEEDOR', 'Proveedor'),
]


class Cliente(models.Model):
    """Cliente o proveedor de la facturación."""
    nombre = models.CharField(max_length=200, verbose_name='Nombre / Razón Social')
    nif_cif = models.CharField(max_length=15, verbose_name='NIF / CIF')
    email = models.EmailField(blank=True, verbose_name='Email')
    direccion = models.CharField(max_length=200, blank=True, verbose_name='Dirección')
    tipo = models.CharField(
        max_length=10, choices=TIPO_CLIENTE_CHOICES, default='CLIENTE',
        verbose_name='Tipo'
    )
    creado_en = models.DateTimeField(auto_now_add=True, verbose_name='Creado en')
    actualizado_en = models.DateTimeField(auto_now=True, verbose_name='Actualizado en')
    portal_token = models.CharField(
        max_length=40, unique=True, blank=True,
        verbose_name='Token del portal del cliente'
    )
    borrado = models.BooleanField(default=False, verbose_name='En papelera')
    borrado_en = models.DateTimeField(null=True, blank=True, verbose_name='Borrado en')

    class Meta:
        verbose_name = 'Cliente'
        verbose_name_plural = 'Clientes'
        ordering = ['nombre']

    def __str__(self):
        return f'{self.nombre} ({self.nif_cif})'

    def save(self, *args, **kwargs):
        if not self.portal_token:
            self.portal_token = generar_token()
        super().save(*args, **kwargs)


class Factura(models.Model):
    """Factura electrónica con preparación Veri*factu (hash encadenado + QR)."""
    serie = models.CharField(max_length=10, default='FAC', verbose_name='Serie')
    numero = models.PositiveIntegerField(verbose_name='Número')
    fecha_expedicion = models.DateField(
        default=timezone.now, verbose_name='Fecha de expedición'
    )
    fecha_operacion = models.DateField(
        default=timezone.now, verbose_name='Fecha de operación'
    )
    cliente = models.ForeignKey(
        Cliente, on_delete=models.PROTECT, related_name='facturas',
        verbose_name='Cliente'
    )
    estado = models.CharField(
        max_length=15, choices=ESTADO_FACTURA_CHOICES, default='BORRADOR',
        verbose_name='Estado'
    )
    es_presupuesto = models.BooleanField(default=False, verbose_name='Es presupuesto')
    base_imponible = models.DecimalField(
        max_digits=12, decimal_places=2, default=0, verbose_name='Base imponible'
    )
    iva_total = models.DecimalField(
        max_digits=12, decimal_places=2, default=0, verbose_name='IVA total'
    )
    irpf_total = models.DecimalField(
        max_digits=12, decimal_places=2, default=0, verbose_name='IRPF total'
    )
    total = models.DecimalField(
        max_digits=12, decimal_places=2, default=0, verbose_name='Total'
    )
    hash_encadenado = models.CharField(
        max_length=64, blank=True, verbose_name='Hash encadenado (Veri*factu)'
    )
    codigo_qr_texto = models.TextField(
        blank=True, verbose_name='Texto del código QR'
    )
    token_verificacion = models.CharField(
        max_length=40, unique=True, blank=True,
        verbose_name='Token de verificación pública'
    )
    ultimo_recordatorio = models.DateTimeField(
        null=True, blank=True, verbose_name='Último recordatorio de cobro'
    )
    factura_rectificativa_de = models.ForeignKey(
        'self', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='rectificativas', verbose_name='Rectifica a factura'
    )
    creado_en = models.DateTimeField(auto_now_add=True, verbose_name='Creado en')
    actualizado_en = models.DateTimeField(auto_now=True, verbose_name='Actualizado en')
    creado_por = models.ForeignKey(
        Usuario, on_delete=models.SET_NULL, null=True, blank=True,
        verbose_name='Creado por'
    )

    borrado = models.BooleanField(default=False, verbose_name='En papelera')
    borrado_en = models.DateTimeField(null=True, blank=True, verbose_name='Borrado en')

    class Meta:
        verbose_name = 'Factura'
        verbose_name_plural = 'Facturas'
        ordering = ['-fecha_expedicion', '-numero']
        unique_together = [['serie', 'numero']]

    def __str__(self):
        return f'{self.serie}-{self.numero:04d} - {self.cliente.nombre}'

    def save(self, *args, **kwargs):
        # Número correlativo automático por año y serie si no se indica
        if not self.numero:
            anio = self.fecha_expedicion.year
            ultimo = Factura.objects.filter(
                serie=self.serie, fecha_expedicion__year=anio
            ).order_by('-numero').first()
            self.numero = (ultimo.numero + 1) if ultimo else 1

        # Hash encadenado simple (preparación Veri*factu)
        if not self.hash_encadenado:
            anterior = Factura.objects.filter(
                serie=self.serie, fecha_expedicion__year=self.fecha_expedicion.year
            ).exclude(pk=self.pk).order_by('-fecha_expedicion', '-numero').first()
            hash_anterior = anterior.hash_encadenado if anterior else '0' * 64
            datos = (
                f'{self.serie}|{self.numero}|{self.fecha_expedicion}|'
                f'{self.cliente.nif_cif}|{self.total}|{hash_anterior}'
            )
            import hashlib
            self.hash_encadenado = hashlib.sha256(datos.encode('utf-8')).hexdigest()

        # Texto QR: URL de verificación o datos clave
        if not self.codigo_qr_texto:
            self.codigo_qr_texto = (
                f'FACTURA {self.serie}-{self.numero:04d}\n'
                f'Cliente: {self.cliente.nombre} ({self.cliente.nif_cif})\n'
                f'Fecha: {self.fecha_expedicion}\n'
                f'Total: {self.total} €\n'
                f'Hash: {self.hash_encadenado[:16]}...'
            )

        # Token para el enlace público de verificación
        if not self.token_verificacion:
            self.token_verificacion = generar_token()

        super().save(*args, **kwargs)

    @property
    def numero_completo(self):
        return f'{self.serie}-{self.numero:04d}'

    def generar_contenido_email_cobro(self):
        """
        Genera el contenido formateado de un email de cobro para enviar al cliente.
        Incluye todos los datos de la factura y un tono profesional de seguimiento.
        """
        from django.utils import timezone

        # Determinar el tono según el estado
        if self.estado == 'BORRADOR':
            tono = "próxima emisión"
        elif self.estado == 'EMITIDA':
            if self.fecha_operacion <= timezone.now().date() - timezone.timedelta(days=30):
                tono = "recordatorio de vencimiento"
            elif self.fecha_operacion <= timezone.now().date() - timezone.timedelta(days=14):
                tono = "atención suave"
            else:
                tono = "recordatorio amable"
        else:
            tono = "confirmación de pago"

        # Construir el asunto según la urgencia
        if self.estado == 'EMITIDA' and self.fecha_operacion < timezone.now().date() - timezone.timedelta(days=30):
            asunto = f'⚠️ FACTURA VENCIDA: {self.serie}-{self.numero:04d}'
        elif self.estado == 'EMITIDA':
            asunto = f'Recordatorio: Factura {self.serie}-{self.numero:04d}'
        else:
            asunto = f'Factura {self.serie}-{self.numero:04d} emitida'

        # Cuerpo del email simplificado pero profesional
        cliente_nombre = self.cliente.nombre if self.cliente else "Cliente"
        total_formateado = f"{self.total:.2f}".replace('.', ',')

        contenido = f"""{tono.upper()}

Hola {cliente_nombre},

Espero que este mensaje le encuentre bien.

Somos conscientes de que a veces los plazos pueden pasar desapercibidos.

La factura {self.serie}-{self.numero:04d} correspondiente a la fecha {self.fecha_operacion.strftime("%d/%m/%Y")} 
por el importe de {total_formateado} € aún está pendiente de cobro.

Podría proceder al pago a través de los siguientes medios:
- Transferencia bancaria a nuestra cuenta
- Tarjeta a través de nuestro portal web seguro
- Contra reembolso (si aplica)

Quedamos a la espera de su confirmación de pago.

Cualquier duda o consulta, no dude en contactar con nosotros.

Saludos cordiales,

[Tu Nombre/Empresa]
[Tu Teléfono de Contacto]
[Tu Email de Contacto]"""

        return {
            'asunto': asunto,
            'contenido': contenido,
            'cliente_email': self.cliente.email or 'no contestado@gestion.es',
            'factura_referencia': self.numero_completo,
            'total': str(self.total),
            'fecha': self.fecha_operacion.strftime('%d/%m/%Y'),
        }

    def puede_editarse(self):
        """Una factura EMITIDA no se puede editar ni borrar directamente."""
        return self.estado == 'BORRADOR'
        """Una factura EMITIDA no se puede editar ni borrar directamente."""
        return self.estado == 'BORRADOR'


class LineaFactura(models.Model):
    """Línea de una factura."""
    factura = models.ForeignKey(
        Factura, on_delete=models.CASCADE, related_name='lineas',
        verbose_name='Factura'
    )
    descripcion = models.CharField(max_length=200, verbose_name='Descripción')
    cantidad = models.DecimalField(
        max_digits=10, decimal_places=2, default=1,
        validators=[MinValueValidator(0)], verbose_name='Cantidad'
    )
    precio_unitario = models.DecimalField(
        max_digits=12, decimal_places=2, default=0,
        validators=[MinValueValidator(0)], verbose_name='Precio unitario (€)'
    )
    iva = models.CharField(
        max_length=2, choices=TIPO_IVA_CHOICES, default='21', verbose_name='IVA (%)'
    )
    irpf = models.DecimalField(
        max_digits=5, decimal_places=2, default=0,
        validators=[MinValueValidator(0)], verbose_name='IRPF (%)'
    )
    subtotal = models.DecimalField(
        max_digits=12, decimal_places=2, default=0, verbose_name='Subtotal (€)'
    )

    class Meta:
        verbose_name = 'Línea de factura'
        verbose_name_plural = 'Líneas de factura'

    def __str__(self):
        return f'{self.descripcion} - {self.cantidad} x {self.precio_unitario} €'

    def save(self, *args, **kwargs):
        # Cálculo automático del subtotal de la línea
        self.subtotal = self.cantidad * self.precio_unitario
        super().save(*args, **kwargs)

    @property
    def iva_calculado(self):
        from decimal import Decimal
        return self.subtotal * (Decimal(self.iva) / Decimal('100'))

    @property
    def irpf_calculado(self):
        return self.subtotal * (self.irpf / 100)

    @property
    def total_linea(self):
        return self.subtotal + self.iva_calculado - self.irpf_calculado


class Gasto(models.Model):
    """Gasto deducible del autónomo."""
    proveedor = models.CharField(max_length=200, verbose_name='Proveedor')
    fecha = models.DateField(default=timezone.now, verbose_name='Fecha')
    base_imponible = models.DecimalField(
        max_digits=12, decimal_places=2, default=0,
        validators=[MinValueValidator(0)], verbose_name='Base imponible (€)'
    )
    iva_deducible = models.DecimalField(
        max_digits=12, decimal_places=2, default=0,
        validators=[MinValueValidator(0)], verbose_name='IVA deducible (€)'
    )
    categoria = models.CharField(max_length=100, blank=True, verbose_name='Categoría')
    archivo_adjunto = models.FileField(
        upload_to='gastos/', blank=True, null=True,
        verbose_name='Ticket / Factura (PDF o imagen)'
    )
    creado_en = models.DateTimeField(auto_now_add=True, verbose_name='Creado en')
    creado_por = models.ForeignKey(
        Usuario, on_delete=models.SET_NULL, null=True, blank=True,
        verbose_name='Creado por'
    )

    borrado = models.BooleanField(default=False, verbose_name='En papelera')
    borrado_en = models.DateTimeField(null=True, blank=True, verbose_name='Borrado en')

    class Meta:
        verbose_name = 'Gasto'
        verbose_name_plural = 'Gastos'
        ordering = ['-fecha']

    def __str__(self):
        return f'{self.proveedor} - {self.fecha}'

    @property
    def total_gasto(self):
        return self.base_imponible + self.iva_deducible


PERIODICIDAD_CHOICES = [
    ('MENSUAL', 'Mensual'),
    ('TRIMESTRAL', 'Trimestral'),
    ('ANUAL', 'Anual'),
]


class PagoFactura(models.Model):
    METODOS = [
        ('TRANSFERENCIA', 'Transferencia'),
        ('EFECTIVO', 'Efectivo'),
        ('TARJETA', 'Tarjeta'),
        ('BIZUM', 'Bizum'),
        ('OTRO', 'Otro'),
    ]
    factura = models.ForeignKey(Factura, on_delete=models.CASCADE, related_name='pagos', verbose_name='Factura')
    fecha = models.DateField(default=timezone.now, verbose_name='Fecha')
    importe = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(0)], verbose_name='Importe (?)')
    metodo = models.CharField(max_length=20, choices=METODOS, default='TRANSFERENCIA', verbose_name='M?todo')
    nota = models.CharField(max_length=200, blank=True, verbose_name='Nota')
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Pago'
        verbose_name_plural = 'Pagos'
        ordering = ['-fecha', '-id']

    def __str__(self):
        return f'Pago {self.importe} ? - {self.factura.numero_completo}'


class FacturaRecurrente(models.Model):
    """Plantilla que genera facturas automáticamente cada periodo."""
    cliente = models.ForeignKey(
        Cliente, on_delete=models.CASCADE, related_name='facturas_recurrentes',
        verbose_name='Cliente'
    )
    concepto = models.CharField(max_length=200, verbose_name='Concepto')
    base = models.DecimalField(
        max_digits=12, decimal_places=2, default=0,
        validators=[MinValueValidator(0)], verbose_name='Base (€)'
    )
    iva = models.CharField(
        max_length=2, choices=TIPO_IVA_CHOICES, default='21', verbose_name='IVA (%)'
    )
    irpf = models.DecimalField(
        max_digits=5, decimal_places=2, default=0,
        validators=[MinValueValidator(0)], verbose_name='IRPF (%)'
    )
    periodicidad = models.CharField(
        max_length=12, choices=PERIODICIDAD_CHOICES, default='MENSUAL',
        verbose_name='Periodicidad'
    )
    proxima_emision = models.DateField(verbose_name='Próxima emisión')
    ultima_emision = models.DateField(null=True, blank=True, verbose_name='Última emisión')
    activa = models.BooleanField(default=True, verbose_name='Activa')
    creado_por = models.ForeignKey(
        Usuario, on_delete=models.SET_NULL, null=True, blank=True,
        verbose_name='Creado por'
    )

    class Meta:
        verbose_name = 'Factura recurrente'
        verbose_name_plural = 'Facturas recurrentes'
        ordering = ['proxima_emision']

    def __str__(self):
        return f'{self.concepto} → {self.cliente.nombre} ({self.periodicidad})'

    def siguiente_fecha(self, desde=None):
        """Calcula la siguiente fecha de emisión tras generar una factura."""
        from datetime import date
        base = desde or self.proxima_emision
        if self.periodicidad == 'MENSUAL':
            mes = base.month + 1
            anio = base.year + (mes - 1) // 12
            mes = (mes - 1) % 12 + 1
            dia = min(base.day, 28)
            return date(anio, mes, dia)
        if self.periodicidad == 'TRIMESTRAL':
            mes = base.month + 3
            anio = base.year + (mes - 1) // 12
            mes = (mes - 1) % 12 + 1
            dia = min(base.day, 28)
            return date(anio, mes, dia)
        return date(base.year + 1, base.month, min(base.day, 28))


class MovimientoBanco(models.Model):
    """Movimiento importado de un extracto bancario (CSV) para conciliar."""
    fecha = models.DateField(verbose_name='Fecha')
    concepto = models.CharField(max_length=300, verbose_name='Concepto')
    importe = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Importe (€)')
    factura = models.ForeignKey(
        Factura, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='movimientos_banco', verbose_name='Factura conciliada'
    )
    creado_por = models.ForeignKey(
        Usuario, on_delete=models.SET_NULL, null=True, blank=True,
        verbose_name='Creado por'
    )
    creado_en = models.DateTimeField(auto_now_add=True, verbose_name='Creado en')

    class Meta:
        verbose_name = 'Movimiento bancario'
        verbose_name_plural = 'Movimientos bancarios'
        ordering = ['-fecha']

    def __str__(self):
        return f'{self.fecha} · {self.concepto[:40]} · {self.importe} €'