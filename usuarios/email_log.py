from .models import EmailLog


def registrar_email(*, tipo, destinatarios, asunto, estado='OK', error='', usuario=None):
    """Guarda un registro de email enviado."""
    if isinstance(destinatarios, (list, tuple)):
        destinatarios = ', '.join(destinatarios)
    try:
        EmailLog.objects.create(
            tipo=tipo,
            destinatarios=str(destinatarios)[:1000],
            asunto=str(asunto)[:255],
            estado=estado,
            error=str(error)[:2000],
            usuario=usuario,
        )
    except Exception:
        # El log no debe romper el flujo principal.
        pass
