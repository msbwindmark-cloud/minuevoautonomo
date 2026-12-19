from django.apps import AppConfig

import sys
import os

sys.path.insert(0, os.path.dirname(__file__))


class UsuariosConfig(AppConfig):
    name = 'usuarios'

    def ready(self):
        """Importar signals cuando la app se carga."""
        import usuarios.signals  # noqa: F401