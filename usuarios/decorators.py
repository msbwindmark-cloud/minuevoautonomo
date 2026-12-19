from functools import wraps

from django.contrib import messages
from django.shortcuts import redirect


def rol_requerido(*roles):
    """Permite el acceso solo a usuarios con uno de los roles indicados (o superusuario)."""
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            user = request.user
            if not user.is_authenticated:
                return redirect('usuarios:login')
            if user.is_superuser or user.tipo_usuario in roles:
                return view_func(request, *args, **kwargs)
            messages.error(request, 'No tienes permisos para acceder a esta sección.')
            return redirect('usuarios:dashboard')
        return _wrapped
    return decorator
