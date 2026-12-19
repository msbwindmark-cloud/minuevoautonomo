"""Middleware que guarda el usuario de la petición actual para la auditoría."""
import threading

_hilo = threading.local()


def usuario_actual():
    """Devuelve el usuario de la petición en curso (o None)."""
    return getattr(_hilo, 'usuario', None)


class UsuarioActualMiddleware:
    """Expone request.user a las señales de auditoría mediante thread-local."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        usuario = getattr(request, 'user', None)
        _hilo.usuario = usuario if usuario and usuario.is_authenticated else None
        try:
            return self.get_response(request)
        finally:
            _hilo.usuario = None
