# Historial de cambios - Gestión Autónomos

Registro cronológico de todo lo hecho en el proyecto. Actualizarlo con cada cambio.

## 19/12/2026

### Configuración y puesta en marcha
- `requirements.txt`, `.gitignore`, `.env.example`.
- Dependencias fijadas: Django 6.0.5.
- Bootstrap 5.3 (Materia), Bootstrap Icons y SweetAlert2 descargados a `static/vendor/` (sin CDN).
- `templates/base.html`: layout con sidebar, toasts de mensajes, estilos globales para
  inputs/selects/textareas y JS común.

### Correcciones
- `SECRET_KEY` acepta `DJANGO_SECRET_KEY` o `SECRET_KEY`.
- `load_dotenv(..., override=True)`: el `.env` del proyecto manda sobre variables de Windows
  (una `EMAIL_HOST_PASSWORD` vieja del sistema impedía el envío de correo).
- Fechas en formularios: `DateInput(format='%Y-%m-%d')` para que carguen en los inputs `type=date`.
- `LineaFactura.iva_calculado`: mezcla de Decimal y float corregida.
- Bugs de búsqueda: `titular__nombre` (no existe) en contratos, `requitos` (typo) en convocatorias.
- El bloque `extra_header` se renderizaba en el `<head>`; movido debajo de la navbar.
- `AuditLog` tenía dos `class Meta` (la segunda anulaba la primera); unificadas.
- `crear_contrato`: faltaba el import de `Usuario` (NameError al abrir el formulario).
- `form_contrato.html` usaba un campo inexistente (`titulo_inmueble`) y no mostraba el estado.
- Eliminada la plantilla duplicada `FormConvocatoria.html` (mayúsculas) en favor de `form_convocatoria.html`.
- Botones secundarios/“Volver” transparentes (`btn-outline-secondary`) convertidos a sólidos en 22 plantillas.

### Recuperación de contraseña
- URLs estándar de Django: `/password-reset/`, `done/`, `<uidb64>/<token>/`, `complete/`.
- 4 plantillas HTML + plantillas de correo (`password_reset_email.html`, `password_reset_subject.txt`).
- Enlace del login actualizado. Verificado el envío real por Gmail.

### Formularios y plantillas
- Plantillas creadas: `base.html`, `lista_clientes.html`, `form_factura.html`,
  `form_plantilla_whatsapp.html`, `crear_usuario.html`, `form_recurrente.html`, `conciliacion.html`, ...
- `InmuebleForm` y `ContratoForm` en `alquileres/forms.py`; alta/edición de inmuebles conectadas.
- Formulario de factura reordenado; número de factura automático (quitado del formulario).
- Botón de ver/ocultar contraseña (ojo rojo) en login, crear usuario y reset de contraseña.

### Login
- Acepta usuario **o email** (si el identificador no es username, se busca por email).

### Funcionalidades nuevas
- **Estimador fiscal en vivo**: IVA (303), IRPF (130) y cuota de autónomo del trimestre.
- **Cashflow predictivo a 90 días** con gráfico SVG y tabla de movimientos.
- **Portal público del cliente** (token por cliente): ver facturas y descargar PDF sin login.
- **Recordatorios de cobro** por email: botón en el detalle y comando `recordatorios_cobro`.
- **Conciliación bancaria**: importación de extracto CSV y casado automático con facturas.
- **Facturación recurrente**: modelo `FacturaRecurrente` + comando `generar_recurrentes`.
- **Libro registro de IVA** por trimestre con exportación CSV (con BOM para Excel).
- **QR de verificación** en el PDF de factura que abre la factura pública (`/verificar/<token>/`).
- **Calendario fiscal** con plazos (303/130, 111/115, 190, 390) y alertas por urgencia.
- **Copias de seguridad**: destinatarios por email (`DestinatarioCopia`), envío de la BD en ZIP
  por email desde `/copias-seguridad/` o con `manage.py copia_seguridad`.
  Destinatarios iniciales: msb.tesla@gmail.com, msebti2@gmail.com.
- **Auditoría automática** de toda la app por signals (ADD/CHANGE/DELETE/LOGIN/LOGOUT/ENVIO),
  consultable en `/auditoria/` con filtros, solo superusuario.
- Enlace al panel admin (pestaña nueva) para superusuarios.

### UI
- Búsqueda AJAX reutilizable en todas las listas (facturas, gastos, clientes, inmuebles,
  contratos, convocatorias, alertas): filtra en vivo por cualquier campo de la tabla.
- Paginación y nota "Mínimo 5 por página" homogénea en todas las listas.
- Botones de cabecera homogeneizados (`btn-sm`), botones de "Volver" sólidos (no transparentes).

### Infraestructura de desarrollo
- **LiveReload** en localhost: `manage.py dev` arranca Django + LiveReload en un solo comando
  (puerto 35730; el 35729 lo ocupa Sublime Text). Configurado solo con `DEBUG=True`.
- **WhiteNoise** instalado y configurado para servir estáticos en producción (PythonAnywhere).
- Endpoint `/health/` y stub `/v1/models` para silenciar sondas externas.
- `AGENTS.md` creado con convenciones y comandos.

## 2026-12-19 (solicitudes de alta y notificaciones)
- Nueva pantalla p?blica `/solicitar-alta/`: guarda la solicitud y avisa por email a los superusuarios.
- Panel `/solicitudes-alta/` (solo superusuario): aprobar crea el usuario y env?a enlace para fijar contrase?a; permite rechazar.
- `/notificaciones/` rellena con datos reales (facturas emitidas vencidas/por vencer, contratos pr?ximos a vencer, convocatorias con plazo cercano, alertas sin leer). Superusuario ve todo.
- Notificaciones con b?squeda, filtro por tipo/urgencia, paginaci?n (10/p?gina) y AJAX en vivo.
- JS global de b?squeda AJAX: escucha `change` (selects) y ?Limpiar? resetea selects.
- Login: ?Solicitar alta? y ?He olvidado mi contrase?a? en dos botones separados.

## 2026 (tandas siguientes: mejoras grandes)
- Dashboard: KPIs, gr?fico ingresos/gastos 6 meses, vencimientos, objetivo mensual (perfil) y resumen trimestral (IVA).
- Modo oscuro/claro con bot?n en barra superior.
- Notificaciones guardadas en BD (sincronizaci?n autom?tica), filtros AJAX, marcar una/todas como le?das, contador en men?.
- B?squeda global (/buscar/).
- Solicitud de alta p?blica + aprobaci?n por superusuario + email para fijar contrase?a.
- Copias de seguridad: resumen semanal (bot?n y comando manage.py resumen_semanal) e historial de emails enviados.
- Ficha cliente 360?.
- Exportaci?n contable CSV.
- Papelera/restaurar: facturas, gastos, clientes, inmuebles, contratos, convocatorias (borrado l?gico).
- Acciones en lote en facturas (marcar pagadas/emitidas).
- Pagos por factura (registro y paso a PAGADA al cubrir total).
- Duplicar factura a borrador.
- Presupuestos (campo es_presupuesto, crear/convertir).
- 2FA por email opcional para superusuario (c?digo OTP, /verificar-otp/).
- Permisos por rol (decorador) aplicados a acciones sensibles de facturaci?n/alquileres/subvenciones + pantalla matriz /permisos-roles/.


## 2026-12 (mejoras)
- Bot?n Ayuda visible para todos los usuarios: modal con gu?a y descarga de PDF.
- QR en ficha de cliente (vCard contacto) y en detalle de factura (datos/enlace); el PDF de factura ya inclu?a QR de verificaci?n.
- Papelera: b?squeda AJAX y paginaci?n; explicaci?n de funcionamiento.
