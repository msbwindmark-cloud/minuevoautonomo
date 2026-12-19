from django.apps import AppConfig

import sys
import os

sys.path.insert(0, os.path.dirname(__file__))


class AlquileresConfig(AppConfig):
    name = 'alquileres'

    def ready(self):
        """Importar signals cuando la app se carga."""
        import alquileres.signals  # noqa: F401
