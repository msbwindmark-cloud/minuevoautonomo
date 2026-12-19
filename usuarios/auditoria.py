"""Utilidades para registrar acciones en la auditoría."""
from .models import AuditLog


def registrar_auditoria(usuario, accion, modelo, registro_id=0, campo='', anterior='', nuevo=''):
    """Crea un registro de auditoría de forma segura (nunca rompe la acción principal)."""
    try:
        AuditLog.objects.create(
            usuario=usuario,
            accion=accion,
            modelo_afectado=modelo,
            registro_id=registro_id or 0,
            campo_cambiado=campo,
            valor_anterior=str(anterior)[:2000],
            valor_nuevo=str(nuevo)[:2000],
        )
    except Exception:
        # La auditoría nunca debe impedir que funcione la app
        pass
