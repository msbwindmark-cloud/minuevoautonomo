from datetime import timedelta

from django.utils import timezone


def notificaciones_count(request):
    """Cuenta avisos pendientes para mostrar en la campana."""
    if not getattr(request, 'user', None) or not request.user.is_authenticated:
        return {'notif_count': 0}

    from alquileres.models import Contrato
    from facturacion.models import Factura
    from subvenciones.models import AlertaSubvencion, Convocatoria

    user = request.user
    hoy = timezone.now().date()
    total = 0

    facturas = Factura.objects.filter(estado='EMITIDA')
    if not user.is_superuser:
        facturas = facturas.filter(creado_por=user)
    for factura in facturas.only('fecha_expedicion'):
        dias = ((factura.fecha_expedicion + timedelta(days=30)) - hoy).days
        if dias <= 15:
            total += 1

    contratos = Contrato.objects.filter(estado='ACTIVO', fecha_fin__gte=hoy, fecha_fin__lte=hoy + timedelta(days=30))
    if not user.is_superuser:
        contratos = contratos.filter(titular=user)
    total += contratos.count()

    total += Convocatoria.objects.filter(
        fecha_limite_solicitud__gte=hoy,
        fecha_limite_solicitud__lte=hoy + timedelta(days=30),
    ).exclude(estado__in=['FINALIZADA', 'ANULADA']).count()

    total += AlertaSubvencion.objects.filter(usuario=user, leida=False).count()
    return {'notif_count': total}
