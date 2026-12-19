from django.apps import AppConfig

import sys
import os

sys.path.insert(0, os.path.dirname(__file__))


class SubvencionesConfig(AppConfig):
    name = 'subvenciones'

    def ready(self):
        """Importar signals cuando la app se carga."""
        import subvenciones.signals  # noqa: F401
