import json
from datetime import datetime, timedelta

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum
from django.http import JsonResponse, HttpResponseRedirect
from django.shortcuts import render, redirect, get_object_or_404
from django.template.loader import render_to_string
from django.urls import reverse, path
from django.utils import timezone
from django.utils.html import format_html
from django.views import View
from django.views.generic import ListView, CreateView, UpdateView, DeleteView

from .models import Usuario, AuditLog
from .forms import CustomUserCreationForm, UserEditForm


# ============================================================
# AUTENTICACIÓN
# ============================================================

def inicio(request):
    """Redirige la raíz del sitio según el estado de sesión."""
    if request.user.is_authenticated:
        return redirect('usuarios:dashboard')
    return redirect('usuarios:login')


@login_required
def crear_usuario(request):
    """Alta de usuarios reservada a superusuarios."""
    if not request.user.es_superusuario:
        messages.error(request, 'Solo un superusuario puede crear usuarios.')
        return redirect('usuarios:dashboard')

    if request.method == 'POST':
        form = CustomUserCreationForm(request.POST)
        if form.is_valid():
            usuario = form.save()
            messages.success(request, f'Usuario {usuario.username} creado correctamente.')
            return redirect('usuarios:dashboard')
    else:
        form = CustomUserCreationForm()

    return render(request, 'usuarios/crear_usuario.html', {'form': form})


def login_view(request):
    """Vista de login: acepta nombre de usuario o email."""
    if request.user.is_authenticated:
        return redirect('usuarios:dashboard')

    if request.method == 'POST':
        # Permitir entrar con email: si el valor no es un username, buscamos por email
        identificador = request.POST.get('username', '').strip()
        if identificador and not Usuario.objects.filter(username=identificador).exists():
            usuario_por_email = Usuario.objects.filter(email__iexact=identificador).first()
            if usuario_por_email:
                datos = request.POST.copy()
                datos['username'] = usuario_por_email.username
                form = AuthenticationForm(request, data=datos)
            else:
                form = AuthenticationForm(request, data=request.POST)
        else:
            form = AuthenticationForm(request, data=request.POST)

        if form.is_valid():
            user = form.get_user()
            login(request, user)
            messages.success(request, f'Bienvenido de nuevo, {user.get_full_name() or user.username}.')

            # Determinar la redirección basada en el tipo de usuario
            if user.tipo_usuario == 'AUTONOMO':
                return redirect('facturacion:lista_facturas')
            elif user.tipo_usuario == 'PROPIETARIO':
                return redirect('alquileres:lista_inmuebles')
            else:
                return redirect('usuarios:dashboard')
    else:
        form = AuthenticationForm()

    return render(request, 'usuarios/login.html', {
        'form': form,
        'title': 'Iniciar sesión',
    })


def logout_view(request):
    """Vista de logout."""
    logout(request)
    messages.info(request, 'Has cerrado sesión correctamente.')
    return redirect('usuarios:login')


# ============================================================
# PERFIL Y USUARIO
# ============================================================

@login_required
def perfil_fiscal_view(request):
    """Vista del perfil fiscal del usuario."""
    usuario = request.user
    if request.method == 'POST':
        form = UserEditForm(request.POST, instance=usuario)
        if form.is_valid():
            form.save()
            messages.success(request, 'Perfil fiscal actualizado correctamente.')
            return redirect('usuarios:perfil')
    else:
        form = UserEditForm(instance=usuario)

    return render(request, 'usuarios/perfil.html', {
        'usuario': usuario,
        'form': form,
    })


@login_required

def dashboard(request):
    """Dashboard principal con resumen y gr?ficos."""
    from alquileres.models import Contrato
    from facturacion.models import Factura, Gasto

    user = request.user
    hoy = timezone.now().date()

    total_facturas = 0
    facturas_pagas = 0
    facturas_pendientes = 0
    total_gastos = 0
    total_contratos = 0
    contratos_activos = 0
    importe_cobrado = 0
    importe_pendiente = 0
    meses_labels = []
    meses_ingresos = []
    meses_gastos = []

    if user.es_autonomo or user.is_superuser:
        qs_facturas = Factura.objects.all() if user.is_superuser else Factura.objects.filter(creado_por=user)
        qs_gastos = Gasto.objects.all() if user.is_superuser else Gasto.objects.filter(creado_por=user)
        total_facturas = qs_facturas.count()
        facturas_pagas = qs_facturas.filter(estado='PAGA').count()
        facturas_pendientes = qs_facturas.filter(estado='EMITIDA').count()
        total_gastos = qs_gastos.aggregate(total=Sum('base_imponible'))['total'] or 0

        for factura in qs_facturas.filter(estado__in=['PAGA', 'EMITIDA']):
            total = float(factura.total)
            if factura.estado == 'PAGA':
                importe_cobrado += total
            else:
                importe_pendiente += total

        # ?ltimos 6 meses
        for i in range(5, -1, -1):
            mes = (hoy.replace(day=1) - timedelta(days=30 * i))
            year, month = mes.year, mes.month
            nombre = mes.strftime('%b %y')
            meses_labels.append(nombre)
            ingresos_mes = 0
            for f in qs_facturas.filter(fecha_expedicion__year=year, fecha_expedicion__month=month).exclude(estado__in=['BORRADOR', 'ANULADA']):
                ingresos_mes += float(f.total)
            gastos_mes = qs_gastos.filter(fecha__year=year, fecha__month=month).aggregate(total=Sum('base_imponible'))['total'] or 0
            meses_ingresos.append(round(ingresos_mes, 2))
            meses_gastos.append(round(float(gastos_mes), 2))

    if user.es_propietario or user.is_superuser:
        qs_contratos = Contrato.objects.all() if user.is_superuser else Contrato.objects.filter(titular=user)
        total_contratos = qs_contratos.count()
        contratos_activos = qs_contratos.filter(estado='ACTIVO').count()

    # Vencimientos pr?ximos
    vencimientos_peligro = []
    if user.es_autonomo or user.is_superuser:
        qs = Factura.objects.filter(estado='EMITIDA')
        if not user.is_superuser:
            qs = qs.filter(creado_por=user)
        for f in qs.select_related('cliente')[:10]:
            dias = ((f.fecha_expedicion + timedelta(days=30)) - hoy).days
            if dias <= 15:
                vencimientos_peligro.append({
                    'titulo': f'Factura {f.numero_completo} - {f.cliente.nombre}',
                    'dias': dias,
                    'url': reverse('facturacion:detalle_factura', args=[f.pk]),
                    'tipo': 'danger' if dias < 0 else 'warning',
                    'texto': f'Vencida hace {-dias} d?as' if dias < 0 else f'Vence en {dias} d?as',
                })

    if user.es_propietario or user.is_superuser:
        qs_c = Contrato.objects.filter(estado='ACTIVO', fecha_fin__gte=hoy, fecha_fin__lte=hoy + timedelta(days=30))
        if not user.is_superuser:
            qs_c = qs_c.filter(titular=user)
        for c in qs_c.select_related('inmueble')[:5]:
            dias = (c.fecha_fin - hoy).days
            vencimientos_peligro.append({
                'titulo': f'Contrato {c.inmueble.titulo}',
                'dias': dias,
                'url': reverse('alquileres:detalle_contrato', args=[c.pk]),
                'tipo': 'warning',
                'texto': f'Vence en {dias} d?as',
            })

    vencimientos_peligro.sort(key=lambda x: x['dias'])
    max_bar = max(meses_ingresos + meses_gastos + [1])
    chart = list(zip(meses_labels, meses_ingresos, meses_gastos))
    chart = [
        {
            'label': l,
            'ingresos': i,
            'gastos': g,
            'ingresos_pct': round((i / max_bar) * 100),
            'gastos_pct': round((g / max_bar) * 100),
        }
        for l, i, g in chart
    ]

    contexto = {
        'usuario': user,
        'total_facturas': total_facturas,
        'facturas_pagas': facturas_pagas,
        'facturas_pendientes': facturas_pendientes,
        'total_gastos': total_gastos,
        'total_contratos': total_contratos,
        'contratos_activos': contratos_activos,
        'importe_cobrado': round(importe_cobrado, 2),
        'importe_pendiente': round(importe_pendiente, 2),
        'vencimientos_peligro': vencimientos_peligro[:8],
        'chart': chart,
        'chart_max': max_bar,
        'meses_labels_json': json.dumps(meses_labels),
        'meses_ingresos_json': json.dumps(meses_ingresos),
        'meses_gastos_json': json.dumps(meses_gastos),
    }
    return render(request, 'usuarios/dashboard.html', contexto)


@login_required
def marcar_alertas_leidas(request):
    """Marca como le?das las alertas de subvenci?n del usuario."""
    from subvenciones.models import AlertaSubvencion
    if request.method == 'POST':
        AlertaSubvencion.objects.filter(usuario=request.user, leida=False).update(leida=True)
        messages.success(request, 'Alertas marcadas como le?das.')
    return redirect('usuarios:notificaciones')


@login_required
def notificaciones(request):
    """Notificaciones: facturas, contratos, convocatorias y alertas."""
    from alquileres.models import Contrato
    from facturacion.models import Factura
    from subvenciones.models import AlertaSubvencion, Convocatoria

    user = request.user
    hoy = timezone.now().date()
    notificaciones = []

    # Facturas emitidas pendientes de cobro (vencidas o que vencen en 15 días)
    facturas = Factura.objects.filter(estado='EMITIDA').select_related('cliente')
    if not user.es_superusuario:
        facturas = facturas.filter(creado_por=user)
    for factura in facturas:
        vencimiento = factura.fecha_expedicion + timedelta(days=30)
        dias = (vencimiento - hoy).days
        if dias < 0:
            urgencia, texto = 'danger', f'vencida hace {-dias} días'
        elif dias <= 15:
            urgencia, texto = 'warning', f'vence en {dias} días'
        else:
            continue
        notificaciones.append({
            'tipo': 'factura',
            'urgencia': urgencia,
            'mensaje': f'Factura {factura.numero_completo} de {factura.cliente.nombre} ({factura.total:.2f} €) {texto}',
            'fecha': vencimiento,
            'url': reverse('facturacion:detalle_factura', args=[factura.pk]),
        })

    # Contratos activos que vencen en los próximos 30 días
    contratos = Contrato.objects.filter(
        estado='ACTIVO', fecha_fin__gte=hoy, fecha_fin__lte=hoy + timedelta(days=30)
    ).select_related('inmueble', 'titular')
    if not user.es_superusuario:
        contratos = contratos.filter(titular=user)
    for contrato in contratos:
        notificaciones.append({
            'tipo': 'contrato',
            'urgencia': 'warning',
            'mensaje': f'Contrato de {contrato.inmueble.titulo} vence el {contrato.fecha_fin.strftime("%d/%m/%Y")}',
            'fecha': contrato.fecha_fin,
            'url': reverse('alquileres:detalle_contrato', args=[contrato.pk]),
        })

    # Convocatorias con plazo abierto que vencen en los próximos 30 días
    convocatorias = Convocatoria.objects.filter(
        fecha_limite_solicitud__gte=hoy,
        fecha_limite_solicitud__lte=hoy + timedelta(days=30),
    ).exclude(estado__in=['FINALIZADA', 'ANULADA'])
    for convocatoria in convocatorias:
        dias = (convocatoria.fecha_limite_solicitud - hoy).days
        notificaciones.append({
            'tipo': 'subvencion',
            'urgencia': 'warning' if dias <= 7 else 'info',
            'mensaje': f'Convocatoria «{convocatoria.titulo}»: plazo hasta el {convocatoria.fecha_limite_solicitud.strftime("%d/%m/%Y")}',
            'fecha': convocatoria.fecha_limite_solicitud,
            'url': reverse('subvenciones:detalle_convocatoria', args=[convocatoria.pk]),
        })

    # Alertas de subvención sin leer
    for alerta in AlertaSubvencion.objects.filter(usuario=user, leida=False)[:5]:
        notificaciones.append({
            'tipo': 'alerta',
            'urgencia': 'info',
            'mensaje': f'Alerta: {alerta.titulo}',
            'fecha': alerta.fecha_alerta,
            'url': reverse('subvenciones:lista_alertas'),
        })

    # Ordenar por fecha descendente
    notificaciones.sort(key=lambda x: x['fecha'], reverse=True)

    # Búsqueda y filtros
    texto = request.GET.get('q', '').strip()
    tipo = request.GET.get('tipo', '')
    urgencia = request.GET.get('urgencia', '')
    if texto:
        notificaciones = [n for n in notificaciones if texto.lower() in n['mensaje'].lower()]
    if tipo:
        notificaciones = [n for n in notificaciones if n['tipo'] == tipo]
    if urgencia:
        notificaciones = [n for n in notificaciones if n['urgencia'] == urgencia]

    # Paginación (10 por página)
    paginador = Paginator(notificaciones, 10)
    pagina = paginador.get_page(request.GET.get('page'))

    return render(request, 'usuarios/notificaciones.html', {
        'notificaciones': pagina,
        'total': paginador.count,
        'q': texto,
        'tipo': tipo,
        'urgencia': urgencia,
        'tipos': [('factura', 'Facturas'), ('contrato', 'Contratos'), ('subvencion', 'Subvenciones'), ('alerta', 'Alertas')],
        'urgencias': [('danger', 'Urgente'), ('warning', 'Aviso'), ('info', 'Información')],
    })


@login_required
def marcar_notificacion_leida(request, pk):
    """Marcar una notificación como leída (AJAX)."""
    if request.method == 'POST':
        # En un caso real, guardarían en la base de datos
        return JsonResponse({'status': 'ok'})
    return JsonResponse({'status': 'error'}, status=400)


@login_required
def calendario_vencimientos(request):
    """Calendario de vencimientos de facturas y contratos."""
    user = request.user
    desde = request.GET.get('desde', '')
    hasta = request.GET.get('hasta', '')

    from facturacion.models import Factura
    from alquileres.models import Contrato

    eventos = []

    if user.es_autonomo:
        facturas = Factura.objects.filter(
            creado_por=user,
            estado='EMITIDA',
        )
        for f in facturas:
            eventos.append({
                'titulo': f'Factura {f.numero_completo}',
                'fecha': f.fecha_expedicion,
                'tipo': 'factura',
                'url': reverse('facturacion:detalle_factura', args=[f.pk]),
                'color': '#dc3545',
            })

    if user.es_propietario:
        contratos = Contrato.objects.filter(
            titular=user,
            estado='ACTIVO',
        )
        for c in contratos:
            eventos.append({
                'titulo': f'Contrato {c.inmueble.titulo}',
                'fecha': c.fecha_fin,
                'tipo': 'contrato',
                'url': reverse('alquileres:detalle_contrato', args=[c.pk]),
                'color': '#28a745',
            })

    # Ordenar por fecha
    eventos.sort(key=lambda x: x['fecha'])

    return render(request, 'usuarios/calendario_vencimientos.html', {
        'eventos': eventos,
        'desde': desde,
        'hasta': hasta,
    })

# ============================================================
# COPIAS DE SEGURIDAD
# ============================================================

def crear_zip_bd():
    """Comprime la base de datos SQLite en memoria y devuelve los bytes."""
    import io
    import os
    import zipfile

    from django.conf import settings

    ruta_bd = str(settings.DATABASES['default']['NAME'])
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archivo_zip:
        archivo_zip.write(ruta_bd, arcname=os.path.basename(ruta_bd))
    return buffer.getvalue()


def enviar_copia_seguridad(destinatarios=None, usuario=None):
    """Env?a la BD comprimida por email. Devuelve la lista de destinatarios usados."""
    from django.conf import settings
    from django.core.mail import EmailMessage

    from .email_log import registrar_email
    from .models import DestinatarioCopia

    if destinatarios is None:
        destinatarios = list(
            DestinatarioCopia.objects.filter(activo=True).values_list('email', flat=True)
        )
    if not destinatarios:
        return []

    sello = timezone.localtime().strftime('%Y%m%d_%H%M%S')
    asunto = f'Copia de seguridad Gesti?n Aut?nomos - {sello}'
    try:
        email = EmailMessage(
            subject=asunto,
            body=(
                'Adjunto la copia comprimida de la base de datos de Gesti?n Aut?nomos.'
                '\n\nGuarda este archivo en un lugar seguro.'
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=destinatarios,
        )
        email.attach(f'copia_seguridad_{sello}.zip', crear_zip_bd(), 'application/zip')
        email.send(fail_silently=False)
        registrar_email(tipo='COPIA', destinatarios=destinatarios, asunto=asunto, estado='OK', usuario=usuario)
    except Exception as error:
        registrar_email(tipo='COPIA', destinatarios=destinatarios, asunto=asunto, estado='ERROR', error=str(error), usuario=usuario)
        raise
    return destinatarios


@login_required
def enviar_resumen_semanal(request):
    """Envía el resumen semanal ahora (solo superusuario)."""
    if not request.user.es_superusuario:
        messages.error(request, 'Solo un superusuario puede hacer esto.')
        return redirect('usuarios:dashboard')
    if request.method == 'POST':
        from io import StringIO
        from django.core.management import call_command
        salida = StringIO()
        try:
            call_command('resumen_semanal', stdout=salida)
            messages.success(request, salida.getvalue().strip() or 'Resumen semanal enviado.')
        except Exception as error:
            messages.error(request, f'No se pudo enviar el resumen: {str(error)[:120]}')
    return redirect('usuarios:copias_seguridad')


@login_required
def copias_seguridad(request):
    """Gestión de destinatarios y envío manual de copias de seguridad."""
    from .auditoria import registrar_auditoria
    from .models import DestinatarioCopia

    if not request.user.es_superusuario:
        messages.error(request, 'Solo un superusuario puede gestionar las copias de seguridad.')
        return redirect('usuarios:dashboard')

    if request.method == 'POST':
        accion = request.POST.get('accion')
        if accion == 'enviar':
            try:
                enviados = enviar_copia_seguridad(usuario=request.user)
                if enviados:
                    messages.success(request, f'Copia de seguridad enviada a: {", ".join(enviados)}')
                    registrar_auditoria(
                        request.user, 'ENVIO', 'CopiaSeguridad', 0,
                        nuevo=f'Copia enviada a: {", ".join(enviados)}',
                    )
                else:
                    messages.warning(request, 'No hay destinatarios activos.')
            except Exception as error:
                messages.error(request, f'No se pudo enviar la copia: {str(error)[:120]}')
        elif accion == 'anadir':
            email_nuevo = (request.POST.get('email') or '').strip().lower()
            if email_nuevo:
                _, creado = DestinatarioCopia.objects.get_or_create(email=email_nuevo)
                if creado:
                    messages.success(request, f'Destinatario {email_nuevo} añadido.')
                else:
                    messages.info(request, f'{email_nuevo} ya estaba en la lista.')
        elif accion == 'eliminar':
            destinatario = get_object_or_404(DestinatarioCopia, pk=request.POST.get('pk'))
            email_borrado = destinatario.email
            destinatario.delete()
            messages.success(request, f'Destinatario {email_borrado} eliminado.')
        return redirect('usuarios:copias_seguridad')

    destinatarios = DestinatarioCopia.objects.all()
    ultima = AuditLog.objects.filter(modelo_afectado='CopiaSeguridad').first()
    return render(request, 'usuarios/copias_seguridad.html', {
        'destinatarios': destinatarios,
        'ultima': ultima,
    })


# ============================================================
# AUDITORÍA
# ============================================================

@login_required
def historial_emails(request):
    """Historial de emails enviados (solo superusuario)."""
    if not request.user.es_superusuario:
        messages.error(request, 'Solo un superusuario puede ver el historial de emails.')
        return redirect('usuarios:dashboard')
    from .models import EmailLog
    qs = EmailLog.objects.select_related('usuario').all()
    q = request.GET.get('q', '').strip()
    tipo = request.GET.get('tipo', '')
    if q:
        qs = qs.filter(Q(destinatarios__icontains=q) | Q(asunto__icontains=q) | Q(error__icontains=q))
    if tipo:
        qs = qs.filter(tipo=tipo)
    paginator = Paginator(qs, 20)
    registros = paginator.get_page(request.GET.get('page'))
    return render(request, 'usuarios/historial_emails.html', {
        'registros': registros, 'q': q, 'tipo': tipo, 'tipos': EmailLog.TIPO_CHOICES,
    })


@login_required
def auditoria(request):
    """Listado filtrable de todos los registros de auditoría."""
    if not request.user.es_superusuario:
        messages.error(request, 'Solo un superusuario puede ver la auditoría.')
        return redirect('usuarios:dashboard')

    registros = AuditLog.objects.select_related('usuario')
    modelo = request.GET.get('modelo', '')
    accion = request.GET.get('accion', '')
    texto = request.GET.get('q', '')
    if modelo:
        registros = registros.filter(modelo_afectado=modelo)
    if accion:
        registros = registros.filter(accion=accion)
    if texto:
        registros = registros.filter(
            Q(usuario__username__icontains=texto)
            | Q(campo_cambiado__icontains=texto)
            | Q(valor_nuevo__icontains=texto)
            | Q(valor_anterior__icontains=texto)
        )

    paginator = Paginator(registros, 25)
    pagina = paginator.get_page(request.GET.get('page'))
    modelos = (
        AuditLog.objects.values_list('modelo_afectado', flat=True)
        .distinct().order_by('modelo_afectado')
    )
    return render(request, 'usuarios/auditoria.html', {
        'registros': pagina,
        'modelos': modelos,
        'acciones': AuditLog.ACCION_CHOICES,
        'modelo': modelo,
        'accion': accion,
        'q': texto,
    })


# ============================================================
# SOLICITUDES DE ALTA
# ============================================================

def solicitar_alta(request):
    """Formulario público para pedir una cuenta. Avisa por email a los superusuarios."""
    from django.conf import settings
    from django.core.mail import EmailMessage

    from .forms import SolicitudAltaForm
    from .models import SolicitudAlta

    if request.user.is_authenticated:
        return redirect('usuarios:dashboard')

    if request.method == 'POST':
        form = SolicitudAltaForm(request.POST)
        if form.is_valid():
            solicitud = form.save()
            destinatarios = list(
                Usuario.objects.filter(is_superuser=True)
                .exclude(email='')
                .values_list('email', flat=True)
            )
            if destinatarios:
                try:
                    EmailMessage(
                        subject=f'Nueva solicitud de alta: {solicitud.nombre} {solicitud.apellidos}',
                        body=(
                            'Ha llegado una nueva solicitud de alta.\n\n'
                            f'Nombre: {solicitud.nombre} {solicitud.apellidos}\n'
                            f'Email: {solicitud.email}\n'
                            f'Teléfono: {solicitud.telefono or "-"}\n'
                            f'Mensaje: {solicitud.mensaje or "-"}\n\n'
                            f'Revísala en: {request.build_absolute_uri(reverse("usuarios:solicitudes_alta"))}'
                        ),
                        from_email=settings.DEFAULT_FROM_EMAIL,
                        to=destinatarios,
                    ).send(fail_silently=True)
                except Exception:
                    pass
            messages.success(request, 'Solicitud enviada. Te avisaremos por email cuando se revise.')
            return redirect('usuarios:login')
    else:
        form = SolicitudAltaForm()
    return render(request, 'usuarios/solicitar_alta.html', {'form': form})


@login_required
def solicitudes_alta(request):
    """Revisión de solicitudes de alta (solo superusuario)."""
    from django.conf import settings

    from .models import SolicitudAlta

    if not request.user.es_superusuario:
        messages.error(request, 'Solo un superusuario puede revisar las solicitudes.')
        return redirect('usuarios:dashboard')

    if request.method == 'POST':
        solicitud = get_object_or_404(SolicitudAlta, pk=request.POST.get('pk'))
        accion = request.POST.get('accion')

        if accion == 'aprobar' and solicitud.estado == 'PENDIENTE':
            base = solicitud.email.split('@')[0]
            username = base
            contador = 1
            while Usuario.objects.filter(username=username).exists():
                contador += 1
                username = f'{base}{contador}'
            usuario = Usuario(
                username=username,
                email=solicitud.email,
                first_name=solicitud.nombre,
                last_name=solicitud.apellidos,
            )
            usuario.set_unusable_password()  # fijará contraseña por el flujo de reset
            usuario.save()
            from django.contrib.auth.forms import PasswordResetForm
            try:
                PasswordResetForm({'email': usuario.email}).save(
                    email_template_name='usuarios/password_reset_email.html',
                    subject_template_name='usuarios/password_reset_subject.txt',
                    from_email=settings.DEFAULT_FROM_EMAIL,
                )
                messages.success(request, f'Usuario {username} creado. Se le ha enviado un enlace para poner contraseña.')
            except Exception as error:
                messages.warning(request, f'Usuario {username} creado, pero no se pudo enviar el enlace: {str(error)[:80]}')
            solicitud.estado = 'APROBADA'
        elif accion == 'rechazar' and solicitud.estado == 'PENDIENTE':
            solicitud.estado = 'RECHAZADA'
            messages.success(request, f'Solicitud de {solicitud.email} rechazada.')

        solicitud.revisado_en = timezone.now()
        solicitud.revisado_por = request.user
        solicitud.save()
        return redirect('usuarios:solicitudes_alta')

    return render(request, 'usuarios/solicitudes_alta.html', {
        'pendientes': SolicitudAlta.objects.filter(estado='PENDIENTE'),
        'revisadas': SolicitudAlta.objects.exclude(estado='PENDIENTE')[:20],
    })
