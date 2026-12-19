# signals.py - App alquileres
import django.db.models as models
from django.db.models.signals import pre_save, post_save, pre_delete
from django.dispatch import receiver

from .models import Inmueble, Contrato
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


# --- Signals para Inmueble ---

@receiver(pre_save, sender=Inmueble)
def auditlog_inmueble_pre_save(sender, instance, **kwargs):
    """Auditoría antes de guardar Inmueble (solo modificaciones, no creaciones)."""
    if instance.pk:
        try:
            existente = Inmueble.objects.get(pk=instance.pk)
            campos_auditar = ['titulo', 'descripcion', 'tipo', 'direccion',
                              'codigo_postal', 'poblacion', 'provincia', 'superficie',
                              'precio_mes', 'activo']
            for campo in campos_auditar:
                viejo = getattr(existente, campo, None)
                nuevo = getattr(instance, campo, None)
                if viejo != nuevo:
                    valor_ant = str(viejo) if viejo is not None else 'NULL'
                    valor_nue = str(nuevo) if nuevo is not None else 'NULL'
                    user = get_current_user() or instance.creado_por
                    AuditLog.objects.create(
                        usuario=user,
                        modelo_afectado='Inmueble',
                        registro_id=instance.pk,
                        campo_cambiado=campo,
                        valor_anterior=valor_ant,
                        valor_nuevo=valor_nue,
                        accion='CHANGE',
                    )
        except Inmueble.DoesNotExist:
            pass


@receiver(post_save, sender=Inmueble)
def auditlog_inmueble_post_save(sender, instance, created, **kwargs):
    """Post-save para Inmueble - registrar creación ADD."""
    if created:
        if not AuditLog.objects.filter(
            modelo_afectado='Inmueble', registro_id=instance.pk, accion='ADD'
        ).exists():
            user = get_current_user()
            AuditLog.objects.create(
                usuario=user,
                modelo_afectado='Inmueble',
                registro_id=instance.pk,
                accion='ADD',
            )


@receiver(pre_delete, sender=Inmueble)
def auditlog_inmueble_pre_delete(sender, instance, **kwargs):
    """Pre-delete para Inmueble."""
    user = get_current_user() or instance.creado_por
    valor_ant = f"{instance.titulo} - {instance.precio_mes}€/mes"
    AuditLog.objects.create(
        usuario=user,
        modelo_afectado='Inmueble',
        registro_id=instance.pk,
        campo_cambiado='',
        valor_anterior=valor_ant,
        valor_nuevo='',
        accion='DELETE',
    )


# --- Signals para Contrato ---

@receiver(pre_save, sender=Contrato)
def auditlog_contrato_pre_save(sender, instance, **kwargs):
    """Auditoría antes de guardar Contrato (solo modificaciones, no creaciones)."""
    if instance.pk:
        try:
            existente = Contrato.objects.get(pk=instance.pk)
            campos_auditar = ['inmueble', 'titular', 'fecha_inicio', 'fecha_fin',
                              'precio_contrato', 'deposito_garantia', 'estado']
            for campo in campos_auditar:
                viejo = getattr(existente, campo, None)
                # Manejo especial para relaciones
                if campo == 'inmueble':
                    nuevo = instance.inmueble.id if instance.inmueble else None
                    viejo_rel = existente.inmueble.id if existente.inmueble else None
                elif campo == 'titular':
                    nuevo = instance.titular.id if instance.titular else None
                    viejo_rel = existente.titular.id if existente.titular else None
                else:
                    nuevo = getattr(instance, campo, None)
                    viejo = getattr(existente, campo, None)

                if viejo_rel != nuevo if campo in ['inmueble', 'titular'] else viejo != nuevo:
                    valor_ant = str(viejo_rel) if viejo_rel is not None else 'NULL'
                    valor_nue = str(nuevo) if nuevo is not None else 'NULL'
                    user = get_current_user() or instance.titular
                    AuditLog.objects.create(
                        usuario=user,
                        modelo_afectado='Contrato',
                        registro_id=instance.pk,
                        campo_cambiado=campo,
                        valor_anterior=valor_ant,
                        valor_nuevo=valor_nue,
                        accion='CHANGE',
                    )
        except Contrato.DoesNotExist:
            pass


@receiver(post_save, sender=Contrato)
def auditlog_contrato_post_save(sender, instance, created, **kwargs):
    """Post-save para Contrato - registrar creación ADD."""
    if created:
        if not AuditLog.objects.filter(
            modelo_afectado='Contrato', registro_id=instance.pk, accion='ADD'
        ).exists():
            user = get_current_user()
            AuditLog.objects.create(
                usuario=user,
                modelo_afectado='Contrato',
                registro_id=instance.pk,
                accion='ADD',
            )


@receiver(pre_delete, sender=Contrato)
def auditlog_contrato_pre_delete(sender, instance, **kwargs):
    """Pre-delete para Contrato."""
    user = get_current_user() or instance.titular
    valor_ant = f"Contrato {instance.inmueble.titulo if instance.inmueble else ''} - {instance.fecha_fin}"
    AuditLog.objects.create(
        usuario=user,
        modelo_afectado='Contrato',
        registro_id=instance.pk,
        campo_cambiado='',
        valor_anterior=valor_ant,
        valor_nuevo='',
        accion='DELETE',
    )