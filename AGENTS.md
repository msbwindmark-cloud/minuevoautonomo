# AGENTS.md - Gestión Autónomos

Guía para agentes de IA (y humanos) que trabajen en este proyecto.
Mantener actualizada cuando se añadan funcionalidades o cambien decisiones.

## Qué es
App Django para autónomos y propietarios: facturación, gastos, alquileres,
subvenciones, herramientas fiscales, copias de seguridad y auditoría.

## Entorno
- Ruta: `C:\wamp64\www\ProyectosDjango\23112026\gestion_autonomos` (Windows, PowerShell)
- Python del venv: `.\venv\Scripts\python.exe` (¡usar siempre este, no el global!)
- Django 6.0.5 · SQLite · Parque: Bootstrap 5.3 (Bootswatch Materia) local en `static/vendor/`
- Configuración por `.env` del proyecto (`load_dotenv(BASE_DIR / '.env', override=True)`)

## Documentación
- `docs/INFRAESTRUCTURA.md` - cómo montar LiveReload (`manage.py dev`), WhiteNoise para
  producción y la copia de seguridad por email (BD en ZIP). Reutilizable en otras apps.
- `docs/HISTORIAL.md` - registro cronológico de todos los cambios.
- `AGENTS.md` (este archivo) - convenciones y estado general del proyecto.

## Comandos
```
.\venv\Scripts\python.exe manage.py dev                  # runserver + LiveReload (usar en local)
.\venv\Scripts\python.exe manage.py runserver            # servidor normal
.\venv\Scripts\python.exe manage.py check                # comprobación
.\venv\Scripts\python.exe manage.py makemigrations
.\venv\Scripts\python.exe manage.py migrate
.\venv\Scripts\python.exe manage.py copia_seguridad      # envía la BD comprimida por email
.\venv\Scripts\python.exe manage.py generar_recurrentes  # emite facturas recurrentes pendientes
.\venv\Scripts\python.exe manage.py recordatorios_cobro [--simular] [--dias 30]
```

## Estructura
- `config/` - settings y urls. `usuarios.urls` se monta en la raíz (`/login/`, no `/usuarios/login/`).
- Apps: `usuarios`, `facturacion`, `alquileres`, `subvenciones`.
- `templates/base.html` - layout global: sidebar, toasts, CSS de inputs, JS común
  (toggle de contraseña y búsqueda AJAX reutilizable).

## Convenciones importantes
- **URLs**: las de `usuarios` van sin prefijo (`/dashboard/`, `/auditoria/`, ...).
- **Botones de cabecera**: usar `{% block extra_header %}`; se renderiza debajo de la navbar
  (nunca en el `<head>`). Botones pequeños (`btn-sm`) en una fila `d-flex gap-2`.
- **Búsqueda AJAX reutilizable** (en `base.html`):
  `<form method="get" class="js-busqueda-ajax" data-ajax-target="#tabla-x">`
  ...y envolver la tabla + paginación en `<div id="tabla-x">`.
  Botón para vaciar: `<button type="button" data-limpiar>`.
- **Inputs de fecha**: usar `forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'})`,
  si no el navegador descarta el valor con locale español.
- **Importes**: mostrar siempre con `|floatformat:2`.
- **Contraseñas**: campos con botón de ojo (`class="toggle-password"` + `data-target="id_del_input"`).
- **Sin `alert()` nativo**: usar `confirmarAccion()` de `static/js/alerts.js` (SweetAlert2 local).
- El CSS de `.map`/favicon ya está resuelto; los 404 de `/.well-known/...` y `/v1/models`
  son sondas del navegador y están atendidas con stubs.

## Funcionalidades clave (dónde vive cada cosa)
- Facturas/gastos/clientes: `facturacion/` (número de factura automático por serie y año).
- Estimador fiscal, cashflow, libro IVA, calendario fiscal: `facturacion/views.py` (sección
  "HERRAMIENTAS FISCALES AVANZADAS"), enlazados en la sidebar.
- Portal público del cliente: `/facturacion/portal/<token>/` (sin login, token por cliente).
- Verificación QR de facturas: `/facturacion/verificar/<token>/`; el QR del PDF apunta ahí.
- Conciliación bancaria: importa CSV del banco y casa ingresos con facturas.
- Facturación recurrente: `FacturaRecurrente` + comando `generar_recurrentes`.
- Copias de seguridad: `/copias-seguridad/` (solo superusuario) envía la BD en ZIP por email
  a los `DestinatarioCopia`; también comando `copia_seguridad`.
- Auditoría: `/auditoria/` (solo superusuario). Se registra todo automáticamente por signals
  (`usuarios/signals.py`): ADD/CHANGE campo a campo/DELETE/LOGIN/LOGOUT/ENVIO.

## Gotchas del entorno
- PowerShell 5.1: no hay `&&`, `&` al final ni `head/tail`; usar comandos separados.
- Comillas anidadas en `python -c "..."` rompen el comando; usar scripts temporales.
- LiveReload: puerto **35730** (el 35729 lo ocupa Sublime Text). Solo con `manage.py dev`.
- Usuario superusuario de referencia: `moha`. Usuario normal: `simon` (msb.motive@gmail.com).
- Tras cambiar templates: Ctrl+F5 en el navegador (o guardar con `manage.py dev` para autorecarga).

## Despliegue (PythonAnywhere)
- `DEBUG=False` en el `.env` del servidor.
- `python manage.py collectstatic` (WhiteNoise sirve los estáticos comprimidos).
- Configurar WSGI de Django apuntando a `config.wsgi`.
- El LiveReload no se activa en producción (solo con DEBUG).
