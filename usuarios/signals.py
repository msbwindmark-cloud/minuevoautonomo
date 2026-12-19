# signals.py - App usuarios
import django.db.models as models
from django.db.models.signals import pre_save, post_save, pre_delete
from django.dispatch import receiver
from .models import Usuario, AuditLog
from django.contrib.auth import get_user_model


@receiver(pre_save, sender=Usuario)
def auditlog_usuario_pre_save(sender, instance, **kwargs):
    """Guardar auditoría antes de guardar un Usuario."""
    # Si es una nueva creación (no tiene pk aún o es None en BD)
    try:
        existente = Usuario.objects.get(pk=instance.pk)
        hay_cambio = False
        campos_cambiados = []

        # Comparar campos que queremos auditar (excluir passwords por seguridad)
        campos_auditar = [
            'tipo_usuario', 'numero_colegiado', 'direccion_fiscal',
            'direccion_fiscal', 'codigo_postal', 'poblacion',
            'provincia', 'pais', 'activo_fiscal',
        ]

        for campo in campos_auditar:
            viejo = getattr(existente, campo, None)
            nuevo = getattr(instance, campo, None)
            if viejo != nuevo:
                hay_cambio = True
                # Guardar valor viejo y nuevo como texto
                valor_ant = str(viejo) if viejo is not None else 'NULL'
                valor_nue = str(nuevo) if nuevo is not None else 'NULL'

                AuditLog.objects.create(
                    usuario=instance,  # El usuario que está saving (puede ser el mismo o distinto en edición)
                    modelo_afectado='Usuario',
                    registro_id=instance.pk,
                    campo_cambiado=campo,
                    valor_anterior=valor_ant,
                    valor_nuevo=valor_nue,
                    accion='CHANGE' if instance.pk else 'ADD',
                )
                campos_cambiados.append(campo)

        # Si no hay cambios, no creamos registro (o podemos crear ADD siempre)
        if not instance.pk:
            # Creación siempre registrada
            if not AuditLog.objects.filter(registro_id=instance.pk, modelo_afectado='Usuario', accion='ADD').exists():
                AuditLog.objects.create(
                    usuario=instance,
                    modelo_afectado='Usuario',
                    registro_id=instance.pk,
                    accion='ADD',
                )

    except Usuario.DoesNotExist:
        # Es una nueva creación
        pass


@receiver(post_save, sender=Usuario)
def auditlog_usuario_post_save(sender, instance, created, **kwargs):
    """Post-save para Usuario - asegurar registro ADD."""
    if created:
        # Verificar que existe el registro ADD
        if not AuditLog.objects.filter(
            modelo_afectado='Usuario', registro_id=instance.pk, accion='ADD'
        ).exists():
            AuditLog.objects.create(
                usuario=instance,
                modelo_afectado='Usuario',
                registro_id=instance.pk,
                accion='ADD',
            )


@receiver(pre_delete, sender=Usuario)
def auditlog_usuario_pre_delete(sender, instance, **kwargs):
    """Pre-delete para Usuario - registrar borrado."""
    AuditLog.objects.create(
        usuario=instance,  # El usuario que se está borrando
        modelo_afectado='Usuario',
        registro_id=instance.pk,
        campo_cambiado='',
        valor_anterior='',
        valor_nuevo='',
        accion='DELETE',
    )