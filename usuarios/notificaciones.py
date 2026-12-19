from datetime import timedelta

from django.urls import reverse
from django.utils import timezone

from .models import Notificacion


def sincronizar_notificaciones(user):
    """Genera/actualiza notificaciones guardadas para un usuario."""
    from alquileres.models import Contrato
    from facturacion.models import Factura
    from subvenciones.models import AlertaSubvencion, Convocatoria

    hoy = timezone.localdate()
    existentes = set(Notificacion.objects.filter(usuario=user, leida=False).values_list('clave', flat=True))
    vistas = set()

    def upsert(*, clave, tipo, urgencia, mensaje, url, fecha):
        vistas.add(clave)
        obj, created = Notificacion.objects.get_or_create(
            usuario=user, clave=clave,
            defaults={
                'tipo': tipo,
                'urgencia': urgencia,
                'mensaje': mensaje[:255],
                'url': url,
                'fecha': fecha,
                'leida': False,
            },
        )
        if not created and not obj.leida:
            # Actualiza datos pero respeta si ya fue le?da
            Notificacion.objects.filter(pk=obj.pk, leida=False).update(
                tipo=tipo, urgencia=urgencia, mensaje=mensaje[:255], url=url, fecha=fecha,
            )

    facturas = Factura.objects.filter(estado='EMITIDA', borrado=False).select_related('cliente')
    if not user.is_superuser:
        facturas = facturas.filter(creado_por=user)
    for factura in facturas:
        vencimiento = factura.fecha_expedicion + timedelta(days=30)
        dias = (vencimiento - hoy).days
        if dias < 0:
            urgencia, texto = 'danger', f'vencida hace {-dias} días'
        elif dias <= 15:
            urgencia, texto = 'warning', f'vence en {dias} días'
        else:
            continue
        upsert(
            clave=f'factura-{factura.pk}',
            tipo='factura', urgencia=urgencia,
            mensaje=f'Factura {factura.numero_completo} de {factura.cliente.nombre} ({factura.total:.2f} €) {texto}',
            url=reverse('facturacion:detalle_factura', args=[factura.pk]),
            fecha=vencimiento,
        )

    contratos = Contrato.objects.filter(estado='ACTIVO', fecha_fin__gte=hoy, fecha_fin__lte=hoy + timedelta(days=30)).select_related('inmueble')
    if not user.is_superuser:
        contratos = contratos.filter(titular=user)
    for contrato in contratos:
        upsert(
            clave=f'contrato-{contrato.pk}',
            tipo='contrato', urgencia='warning',
            mensaje=f'Contrato de {contrato.inmueble.titulo} vence el {contrato.fecha_fin.strftime("%d/%m/%Y")}',
            url=reverse('alquileres:detalle_contrato', args=[contrato.pk]),
            fecha=contrato.fecha_fin,
        )

    convocatorias = Convocatoria.objects.filter(
        fecha_limite_solicitud__gte=hoy, fecha_limite_solicitud__lte=hoy + timedelta(days=30),
    ).exclude(estado__in=['FINALIZADA', 'ANULADA'])
    for convocatoria in convocatorias:
        dias = (convocatoria.fecha_limite_solicitud - hoy).days
        upsert(
            clave=f'convocatoria-{convocatoria.pk}',
            tipo='subvencion', urgencia='warning' if dias <= 7 else 'info',
            mensaje=f'Convocatoria «{convocatoria.titulo}»: plazo hasta el {convocatoria.fecha_limite_solicitud.strftime("%d/%m/%Y")}',
            url=reverse('subvenciones:detalle_convocatoria', args=[convocatoria.pk]),
            fecha=convocatoria.fecha_limite_solicitud,
        )

    for alerta in AlertaSubvencion.objects.filter(usuario=user, leida=False):
        upsert(
            clave=f'alerta-{alerta.pk}',
            tipo='alerta', urgencia='info',
            mensaje=f'Alerta: {alerta.titulo}',
            url=reverse('subvenciones:lista_alertas'),
            fecha=alerta.fecha_alerta,
        )

    # Las que ya no aplican y no estaban leídas: se eliminan para no acumular basura.
    obsoletas = existentes - vistas
    if obsoletas:
        Notificacion.objects.filter(usuario=user, leida=False, clave__in=obsoletas).delete()
