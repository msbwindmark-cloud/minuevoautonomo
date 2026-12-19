# signals.py - App facturacion
import django.db.models as models
from django.db.models.signals import pre_save, post_save, pre_delete
from django.dispatch import receiver

from .models import Factura, LineaFactura, Gasto, Cliente
from usuarios.models import AuditLog


# --- Función auxiliar para obtener usuario actual ---
def get_current_user():
    """Intentar obtener el usuario actual desde el hilo actual."""
    from django.contrib.auth import get_user
    try:
        user = get_user()
        if user and user.is_authenticated:
            return user
    except:
        pass
    return None


# --- Signals para Factura ---

@receiver(pre_save, sender=Factura)
def auditlog_factura_pre_save(sender, instance, **kwargs):
    """Auditoría antes de guardar Factura (solo para modificaciones, no creaciones)."""
    if instance.pk:
        try:
            existente = Factura.objects.get(pk=instance.pk)
            campos_auditar = [
                'serie', 'numero', 'fecha_expedicion', 'fecha_operacion',
                'cliente', 'estado', 'base_imponible', 'iva_total',
                'irpf_total', 'total', 'hash_encadenado', 'factura_rectificativa_de'
            ]
            hay_cambio = False

            for campo in campos_auditar:
                viejo = getattr(existente, campo, None)
                # Usamos un accessor seguro para relaciones
                if campo == 'cliente':
                    nuevo = instance.cliente.id if instance.cliente else None
                    viejo_rel = existente.cliente.id if existente.cliente else None
                else:
                    nuevo = getattr(instance, campo, None)
                    viejo = getattr(existente, campo, None)

                if viejo != nuevo:
                    hay_cambio = True
                    valor_ant = str(viejo) if viejo is not None else 'NULL'
                    valor_nue = str(nuevo) if nuevo is not None else 'NULL'

                    user = get_current_user() or instance.creado_por
                    AuditLog.objects.create(
                        usuario=user if user else instance.creado_por,
                        modelo_afectado='Factura',
                        registro_id=instance.pk,
                        campo_cambiado=campo,
                        valor_anterior=valor_ant,
                        valor_nuevo=valor_nue,
                        accion='CHANGE',
                    )
                    # No break, continuar con todos los campos cambiados

        except Factura.DoesNotExist:
            # Es una nueva creación, no hacemos nada aquí (lo hará post_save)
            pass


@receiver(post_save, sender=Factura)
def auditlog_factura_post_save(sender, instance, created, **kwargs):
    """Post-save para Factura - registrar creación ADD."""
    if created:
        # Verificar que existe el registro ADD (solo si no fue creado ya en pre_save -aunque quitamos esa parte-)
        if not AuditLog.objects.filter(
            modelo_afectado='Factura', registro_id=instance.pk, accion='ADD'
        ).exists():
            user = get_current_user() or instance.creado_por
            AuditLog.objects.create(
                usuario=user,
                modelo_afectado='Factura',
                registro_id=instance.pk,
                accion='ADD',
            )


@receiver(post_save, sender=Factura)
def auditlog_factura_post_save(sender, instance, created, **kwargs):
    """Post-save para Factura."""
    if created:
        if not AuditLog.objects.filter(
            modelo_afectado='Factura', registro_id=instance.pk, accion='ADD'
        ).exists():
            user = get_current_user() or instance.creado_por
            AuditLog.objects.create(
                usuario=user,
                modelo_afectado='Factura',
                registro_id=instance.pk,
                accion='ADD',
            )


@receiver(pre_delete, sender=Factura)
def auditlog_factura_pre_delete(sender, instance, **kwargs):
    """Auditoría antes de borrar Factura."""
    user = get_current_user() or instance.creado_por
    # Guardar info de la factura antes de borrar
    valor_anterior = f"{instance.serie}-{instance.numero:04d} - {instance.total}€"
    AuditLog.objects.create(
        usuario=user,
        modelo_afectado='Factura',
        registro_id=instance.pk,
        campo_cambiado='',
        valor_anterior=valor_anterior,
        valor_nuevo='',
        accion='DELETE',
    )


# --- Signals para LineaFactura ---

@receiver(pre_save, sender=LineaFactura)
def auditlog_lineafactura_pre_save(sender, instance, **kwargs):
    """Auditoría antes de guardar LineaFactura (solo para modificaciones, no creaciones)."""
    if instance.pk:
        try:
            existente = LineaFactura.objects.get(pk=instance.pk)
            campos_auditar = ['descripcion', 'cantidad', 'precio_unitario', 'iva', 'irpf']
            for campo in campos_auditar:
                viejo = getattr(existente, campo, None)
                nuevo = getattr(instance, campo, None)
                if viejo != nuevo:
                    valor_ant = str(viejo) if viejo is not None else 'NULL'
                    valor_nue = str(nuevo) if nuevo is not None else 'NULL'
                    user = get_current_user() or instance.factura.creado_por if instance.factura else None
                    AuditLog.objects.create(
                        usuario=user,
                        modelo_afectado='LineaFactura',
                        registro_id=instance.pk,
                        campo_cambiado=campo,
                        valor_anterior=valor_ant,
                        valor_nuevo=valor_nue,
                        accion='CHANGE',
                    )
        except LineaFactura.DoesNotExist:
            pass


@receiver(post_save, sender=LineaFactura)
def auditlog_lineafactura_post_save(sender, instance, created, **kwargs):
    """Post-save para LineaFactura - registrar creación ADD."""
    if created:
        if not AuditLog.objects.filter(
            modelo_afectado='LineaFactura', registro_id=instance.pk, accion='ADD'
        ).exists():
            user = get_current_user()
            AuditLog.objects.create(
                usuario=user,
                modelo_afectado='LineaFactura',
                registro_id=instance.pk,
                accion='ADD',
            )


@receiver(pre_delete, sender=LineaFactura)
def auditlog_lineafactura_pre_delete(sender, instance, **kwargs):
    """Pre-delete para LineaFactura."""
    user = get_current_user() or instance.factura.creado_por if instance.factura else None
    AuditLog.objects.create(
        usuario=user,
        modelo_afectado='LineaFactura',
        registro_id=instance.pk,
        campo_cambiado='',
        valor_anterior='',
        valor_nuevo='',
        accion='DELETE',
    )


# --- Signals para Gasto ---

@receiver(pre_save, sender=Gasto)
def auditlog_gasto_pre_save(sender, instance, **kwargs):
    """Auditoría antes de guardar Gasto (solo para modificaciones, no creaciones)."""
    if instance.pk:
        try:
            existente = Gasto.objects.get(pk=instance.pk)
            campos_auditar = ['proveedor', 'fecha', 'base_imponible', 'iva_deducible', 'categoria']
            for campo in campos_auditar:
                viejo = getattr(existente, campo, None)
                nuevo = getattr(instance, campo, None)
                if viejo != nuevo:
                    valor_ant = str(viejo) if viejo is not None else 'NULL'
                    valor_nue = str(nuevo) if nuevo is not None else 'NULL'
                    user = get_current_user() or instance.creado_por
                    AuditLog.objects.create(
                        usuario=user,
                        modelo_afectado='Gasto',
                        registro_id=instance.pk,
                        campo_cambiado=campo,
                        valor_anterior=valor_ant,
                        valor_nuevo=valor_nue,
                        accion='CHANGE',
                    )
        except Gasto.DoesNotExist:
            pass


@receiver(post_save, sender=Gasto)
def auditlog_gasto_post_save(sender, instance, created, **kwargs):
    """Post-save para Gasto - registrar creación ADD."""
    if created:
        if not AuditLog.objects.filter(
            modelo_afectado='Gasto', registro_id=instance.pk, accion='ADD'
        ).exists():
            user = get_current_user()
            AuditLog.objects.create(
                usuario=user,
                modelo_afectado='Gasto',
                registro_id=instance.pk,
                accion='ADD',
            )


@receiver(pre_delete, sender=Gasto)
def auditlog_gasto_pre_delete(sender, instance, **kwargs):
    """Pre-delete para Gasto."""
    user = get_current_user() or instance.creado_por
    AuditLog.objects.create(
        usuario=user,
        modelo_afectado='Gasto',
        registro_id=instance.pk,
        campo_cambiado='',
        valor_anterior='',
        valor_nuevo='',
        accion='DELETE',
    )