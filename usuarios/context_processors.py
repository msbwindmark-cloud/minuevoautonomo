def notificaciones_count(request):
    """Cuenta avisos pendientes para mostrar en la campana."""
    if not getattr(request, 'user', None) or not request.user.is_authenticated:
        return {'notif_count': 0}

    from .models import Notificacion
    from .notificaciones import sincronizar_notificaciones

    try:
        sincronizar_notificaciones(request.user)
        total = Notificacion.objects.filter(usuario=request.user, leida=False).count()
    except Exception:
        total = 0
    return {'notif_count': total}
