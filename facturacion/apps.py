from django.apps import AppConfig

import sys
import os

sys.path.insert(0, os.path.dirname(__file__))


class FacturacionConfig(AppConfig):
    name = 'facturacion'

    def ready(self):
        """Importar signals cuando la app se carga."""
        import facturacion.signals  # noqa: F401
