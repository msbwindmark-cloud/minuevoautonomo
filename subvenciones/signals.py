# signals.py - App subvenciones
import django.db.models as models
from django.db.models.signals import pre_save, post_save, pre_delete
from django.dispatch import receiver

from .models import Convocatoria, AlertaSubvencion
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


# --- Signals para Convocatoria ---

@receiver(pre_save, sender=Convocatoria)
def auditlog_convocatoria_pre_save(sender, instance, **kwargs):
    """Auditoría antes de guardar Convocatoria (solo modificaciones, no creaciones)."""
    if instance.pk:
        try:
            existente = Convocatoria.objects.get(pk=instance.pk)
            campos_auditar = ['titulo', 'descripcion', 'entidad_Convocante',
                              'class_convocatoria', 'estado', 'fecha_publicacion',
                              'fecha_limite_solicitud', 'importe_total', 'requisitos']
            for campo in campos_auditar:
                viejo = getattr(existente, campo, None)
                nuevo = getattr(instance, campo, None)
                if viejo != nuevo:
                    valor_ant = str(viejo) if viejo is not None else 'NULL'
                    valor_nue = str(nuevo) if nuevo is not None else 'NULL'
                    user = get_current_user() or instance.creado_por
                    AuditLog.objects.create(
                        usuario=user,
                        modelo_afectado='Convocatoria',
                        registro_id=instance.pk,
                        campo_cambiado=campo,
                        valor_anterior=valor_ant,
                        valor_nuevo=valor_nue,
                        accion='CHANGE',
                    )
        except Convocatoria.DoesNotExist:
            pass


@receiver(post_save, sender=Convocatoria)
def auditlog_convocatoria_post_save(sender, instance, created, **kwargs):
    """Post-save para Convocatoria - registrar creación ADD."""
    if created:
        if not AuditLog.objects.filter(
            modelo_afectado='Convocatoria', registro_id=instance.pk, accion='ADD'
        ).exists():
            user = get_current_user()
            AuditLog.objects.create(
                usuario=user,
                modelo_afectado='Convocatoria',
                registro_id=instance.pk,
                accion='ADD',
            )


@receiver(pre_delete, sender=Convocatoria)
def auditlog_convocatoria_pre_delete(sender, instance, **kwargs):
    """Pre-delete para Convocatoria."""
    user = get_current_user() or instance.creado_por
    valor_ant = f"{instance.titulo} - {instance.entidad_Convocante}"
    AuditLog.objects.create(
        usuario=user,
        modelo_afectado='Convocatoria',
        registro_id=instance.pk,
        campo_cambiado='',
        valor_anterior=valor_ant,
        valor_nuevo='',
        accion='DELETE',
    )


# --- Signals para AlertaSubvencion ---

@receiver(pre_save, sender=AlertaSubvencion)
def auditlog_alertasubvencion_pre_save(sender, instance, **kwargs):
    """Auditoría antes de guardar AlertaSubvencion (solo modificaciones, no creaciones)."""
    if instance.pk:
        try:
            existente = AlertaSubvencion.objects.get(pk=instance.pk)
            campos_auditar = ['usuario', 'convocatoria', 'titulo', 'descripcion',
                              'fecha_alerta', 'leida']
            for campo in campos_auditar:
                viejo = getattr(existente, campo, None)
                nuevo = getattr(instance, campo, None)
                if viejo != nuevo:
                    valor_ant = str(viejo) if viejo is not None else 'NULL'
                    valor_nue = str(nuevo) if nuevo is not None else 'NULL'
                    user = get_current_user() or instance.usuario
                    AuditLog.objects.create(
                        usuario=user,
                        modelo_afectado='AlertaSubvencion',
                        registro_id=instance.pk,
                        campo_cambiado=campo,
                        valor_anterior=valor_ant,
                        valor_nuevo=valor_nue,
                        accion='CHANGE',
                    )
        except AlertaSubvencion.DoesNotExist:
            pass


@receiver(post_save, sender=AlertaSubvencion)
def auditlog_alertasubvencion_post_save(sender, instance, created, **kwargs):
    """Post-save para AlertaSubvencion - registrar creación ADD."""
    if created:
        if not AuditLog.objects.filter(
            modelo_afectado='AlertaSubvencion', registro_id=instance.pk, accion='ADD'
        ).exists():
            user = get_current_user()
            AuditLog.objects.create(
                usuario=user,
                modelo_afectado='AlertaSubvencion',
                registro_id=instance.pk,
                accion='ADD',
            )


@receiver(pre_delete, sender=AlertaSubvencion)
def auditlog_alertasubvencion_pre_delete(sender, instance, **kwargs):
    """Pre-delete para AlertaSubvencion."""
    user = get_current_user() or instance.usuario
    valor_ant = f"Alerta: {instance.titulo} para {instance.usuario.username}"
    AuditLog.objects.create(
        usuario=user,
        modelo_afectado='AlertaSubvencion',
        registro_id=instance.pk,
        campo_cambiado='',
        valor_anterior=valor_ant,
        valor_nuevo='',
        accion='DELETE',
    )