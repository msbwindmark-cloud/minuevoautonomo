"""Auditoría automática de toda la aplicación.

Registra en AuditLog:
- Creaciones, modificaciones (campo a campo) y borrados de cualquier modelo.
- Inicios y cierres de sesión.
"""
from django.contrib.auth.signals import user_logged_in, user_logged_out
from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver

from .auditoria import registrar_auditoria
from .middleware import usuario_actual

# Modelos que no se auditan (ruido o recursión)
MODELOS_IGNORADOS = {
    'AuditLog',
    'Session',
    'ContentType',
    'Permission',
    'LogEntry',
}

# Campos que nunca se guardan en la auditoría (seguridad)
CAMPOS_SECRETOS = {'password', 'last_login'}


def _ignorar(sender):
    return sender.__name__ in MODELOS_IGNORADOS


def _resumen(instance):
    """Texto legible con los valores principales del registro."""
    partes = []
    for campo in instance._meta.fields:
        if campo.name in CAMPOS_SECRETOS:
            continue
        try:
            valor = getattr(instance, campo.name)
        except Exception:
            continue
        if valor in (None, ''):
            continue
        partes.append(f'{campo.name}={valor}')
    return ' | '.join(partes)[:2000]


@receiver(pre_save)
def guardar_estado_anterior(sender, instance, **kwargs):
    """Guarda una copia del estado en BD antes de modificarlo."""
    if _ignorar(sender) or not instance.pk:
        instance._estado_anterior = None
        return
    try:
        instance._estado_anterior = sender.objects.get(pk=instance.pk)
    except sender.DoesNotExist:
        instance._estado_anterior = None


@receiver(post_save)
def auditar_guardado(sender, instance, created, **kwargs):
    if _ignorar(sender):
        return
    usuario = usuario_actual()

    if created:
        registrar_auditoria(
            usuario, 'ADD', sender.__name__, instance.pk,
            nuevo=_resumen(instance),
        )
        return

    anterior = getattr(instance, '_estado_anterior', None)
    if anterior is None:
        return
    for campo in instance._meta.fields:
        if campo.name in CAMPOS_SECRETOS:
            continue
        viejo = getattr(anterior, campo.name)
        nuevo = getattr(instance, campo.name)
        if viejo != nuevo:
            registrar_auditoria(
                usuario, 'CHANGE', sender.__name__, instance.pk,
                campo=campo.name, anterior=viejo, nuevo=nuevo,
            )


@receiver(post_delete)
def auditar_borrado(sender, instance, **kwargs):
    if _ignorar(sender):
        return
    registrar_auditoria(
        usuario_actual(), 'DELETE', sender.__name__, instance.pk,
        anterior=_resumen(instance),
    )


@receiver(user_logged_in)
def auditar_login(sender, request, user, **kwargs):
    registrar_auditoria(user, 'LOGIN', 'Sesión', user.pk, nuevo=f'Entra {user.get_username()}')


@receiver(user_logged_out)
def auditar_logout(sender, request, user, **kwargs):
    if user:
        registrar_auditoria(user, 'LOGOUT', 'Sesión', user.pk, anterior=f'Sale {user.get_username()}')
