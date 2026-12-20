import json
from datetime import datetime, timedelta

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.core.paginator import Paginator
from django.db.models import Q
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



def _enviar_otp(usuario):
    import random
    from django.core.mail import EmailMessage
    from django.conf import settings
    codigo = f"{random.randint(0, 999999):06d}"
    usuario.otp_codigo = codigo
    usuario.otp_expira = timezone.now() + timedelta(minutes=10)
    usuario.save(update_fields=['otp_codigo', 'otp_expira'])
    EmailMessage(
        subject='Tu c?digo de verificaci?n - Gesti?n Aut?nomos',
        body=f'Tu c?digo de verificaci?n es: {codigo}\n\nCaduca en 10 minutos.',
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[usuario.email],
    ).send(fail_silently=False)


def verificar_otp(request):
    user_id = request.session.get('pending_2fa_user_id')
    if not user_id:
        return redirect('usuarios:login')
    usuario = Usuario.objects.filter(pk=user_id).first()
    if not usuario:
        return redirect('usuarios:login')
    if request.method == 'POST':
        codigo = (request.POST.get('codigo') or '').strip()
        if usuario.otp_codigo and usuario.otp_expira and timezone.now() <= usuario.otp_expira and codigo == usuario.otp_codigo:
            usuario.otp_codigo = ''
            usuario.otp_expira = None
            usuario.save(update_fields=['otp_codigo', 'otp_expira'])
            login(request, usuario)
            request.session.pop('pending_2fa_user_id', None)
            messages.success(request, f'Bienvenido, {usuario.get_full_name() or usuario.username}.')
            return redirect('usuarios:dashboard')
        messages.error(request, 'C?digo incorrecto o caducado.')
    return render(request, 'usuarios/verificar_otp.html')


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
            # 2FA por email (opcional, recomendado para superusuario)
            if user.is_superuser and getattr(user, 'doble_factor_activo', False) and user.email:
                try:
                    _enviar_otp(user)
                    request.session['pending_2fa_user_id'] = user.pk
                    messages.info(request, 'Te hemos enviado un c?digo de verificaci?n a tu email.')
                    return redirect('usuarios:verificar_otp')
                except Exception as error:
                    messages.error(request, f'No se pudo enviar el c?digo 2FA: {str(error)[:80]}')
                    return render(request, 'usuarios/login.html', {'form': form, 'title': 'Iniciar sesi?n'})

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
        qs_facturas = Factura.objects.filter(borrado=False) if user.is_superuser else Factura.objects.filter(creado_por=user, borrado=False)
        qs_gastos = Gasto.objects.filter(borrado=False) if user.is_superuser else Gasto.objects.filter(creado_por=user, borrado=False)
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
        qs = Factura.objects.filter(estado='EMITIDA', borrado=False)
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

    # Objetivo mensual
    ingreso_mes_actual = 0
    objetivo = float(getattr(user, 'objetivo_mensual', 0) or 0)
    if user.es_autonomo or user.is_superuser:
        qs_obj = Factura.objects.filter(borrado=False) if user.is_superuser else Factura.objects.filter(creado_por=user, borrado=False)
        for f in qs_obj.filter(fecha_expedicion__year=hoy.year, fecha_expedicion__month=hoy.month).exclude(estado__in=['BORRADOR', 'ANULADA']):
            ingreso_mes_actual += float(f.total)
    progreso_objetivo = min(100, round((ingreso_mes_actual / objetivo) * 100)) if objetivo > 0 else 0

    # Resumen trimestral
    trimestre = (hoy.month - 1) // 3 + 1
    mes_inicio = (trimestre - 1) * 3 + 1
    meses_trim = [mes_inicio, mes_inicio + 1, mes_inicio + 2]
    ingresos_trim = 0
    gastos_trim = 0
    iva_repercutido_trim = 0
    iva_soportado_trim = 0
    if user.es_autonomo or user.is_superuser:
        qs_t = Factura.objects.filter(borrado=False) if user.is_superuser else Factura.objects.filter(creado_por=user, borrado=False)
        for f in qs_t.filter(fecha_expedicion__year=hoy.year, fecha_expedicion__month__in=meses_trim).exclude(estado__in=['BORRADOR', 'ANULADA']):
            base = sum((l.subtotal for l in f.lineas.all()), 0)
            iva = sum((l.iva_calculado for l in f.lineas.all()), 0)
            ingresos_trim += float(base)
            iva_repercutido_trim += float(iva)
        qs_g = Gasto.objects.filter(borrado=False) if user.is_superuser else Gasto.objects.filter(creado_por=user, borrado=False)
        for g in qs_g.filter(fecha__year=hoy.year, fecha__month__in=meses_trim):
            gastos_trim += float(g.base_imponible)
            iva_soportado_trim += float(g.base_imponible) * float(g.iva_deducible) / 100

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
        'objetivo_mensual': objetivo,
        'ingreso_mes_actual': round(ingreso_mes_actual, 2),
        'progreso_objetivo': progreso_objetivo,
        'trimestre': trimestre,
        'ingresos_trim': round(ingresos_trim, 2),
        'gastos_trim': round(gastos_trim, 2),
        'resultado_trim': round(ingresos_trim - gastos_trim, 2),
        'iva_repercutido_trim': round(iva_repercutido_trim, 2),
        'iva_soportado_trim': round(iva_soportado_trim, 2),
        'iva_trim': round(iva_repercutido_trim - iva_soportado_trim, 2),
    }
    return render(request, 'usuarios/dashboard.html', contexto)


@login_required
def marcar_alertas_leidas(request):
    from .models import Notificacion
    if request.method == 'POST':
        Notificacion.objects.filter(usuario=request.user, leida=False).update(leida=True)
        from subvenciones.models import AlertaSubvencion
        AlertaSubvencion.objects.filter(usuario=request.user, leida=False).update(leida=True)
        messages.success(request, 'Notificaciones marcadas como leidas.')
    return redirect('usuarios:notificaciones')


@login_required
def marcar_notificacion_leida(request, pk):
    from .models import Notificacion
    if request.method == 'POST':
        Notificacion.objects.filter(pk=pk, usuario=request.user).update(leida=True)
    return redirect('usuarios:notificaciones')


@login_required
def notificaciones(request):
    from .models import Notificacion
    from .notificaciones import sincronizar_notificaciones

    sincronizar_notificaciones(request.user)
    qs = Notificacion.objects.filter(usuario=request.user)

    texto = request.GET.get('q', '').strip()
    tipo = request.GET.get('tipo', '')
    urgencia = request.GET.get('urgencia', '')
    estado = request.GET.get('estado', '')

    if texto:
        qs = qs.filter(mensaje__icontains=texto)
    if tipo:
        qs = qs.filter(tipo=tipo)
    if urgencia:
        qs = qs.filter(urgencia=urgencia)
    if estado == 'no_leidas':
        qs = qs.filter(leida=False)
    elif estado == 'leidas':
        qs = qs.filter(leida=True)

    paginador = Paginator(qs, 10)
    pagina = paginador.get_page(request.GET.get('page'))

    return render(request, 'usuarios/notificaciones.html', {
        'notificaciones': pagina,
        'total': paginador.count,
        'q': texto,
        'tipo': tipo,
        'urgencia': urgencia,
        'estado': estado,
        'tipos': Notificacion.TIPO_CHOICES,
        'urgencias': Notificacion.URGENCIA_CHOICES,
        'estados': [('no_leidas', 'No leidas'), ('leidas', 'Leidas')],
    })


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

    qs = DestinatarioCopia.objects.all()
    q = (request.GET.get('q') or '').strip()
    activo = request.GET.get('activo', '')
    if q:
        qs = qs.filter(email__icontains=q)
    if activo == '1':
        qs = qs.filter(activo=True)
    elif activo == '0':
        qs = qs.filter(activo=False)
    qs = qs.order_by('-creado_en')
    paginator = Paginator(qs, 10)
    destinatarios = paginator.get_page(request.GET.get('page'))
    ultima = AuditLog.objects.filter(modelo_afectado='CopiaSeguridad').first()
    return render(request, 'usuarios/copias_seguridad.html', {
        'destinatarios': destinatarios,
        'ultima': ultima,
        'q': q,
        'activo': activo,
        'total': paginator.count,
    })


# ============================================================
# AUDITORÍA
# ============================================================

@login_required
def buscar_global(request):
    q = (request.GET.get('q') or '').strip()
    resultados = {}
    total = 0
    if q:
        from facturacion.models import Factura, Cliente, Gasto
        from alquileres.models import Contrato, Inmueble
        from subvenciones.models import Convocatoria

        facturas = Factura.objects.filter(
            Q(numero__icontains=q) | Q(serie__icontains=q) | Q(cliente__nombre__icontains=q)
        ).select_related('cliente').order_by('-fecha_expedicion')[:8]
        clientes = Cliente.objects.filter(borrado=False).filter(
            Q(nombre__icontains=q) | Q(nif_cif__icontains=q) | Q(email__icontains=q)
        ).order_by('nombre')[:8]
        gastos = Gasto.objects.filter(
            Q(proveedor__icontains=q) | Q(categoria__icontains=q)
        ).order_by('-fecha')[:8]
        contratos = Contrato.objects.filter(
            Q(inmueble__titulo__icontains=q) | Q(inmueble__direccion__icontains=q) | Q(titular__username__icontains=q)
        ).select_related('inmueble').order_by('-fecha_inicio')[:8]
        inmuebles = Inmueble.objects.filter(
            Q(titulo__icontains=q) | Q(direccion__icontains=q) | Q(poblacion__icontains=q)
        ).order_by('titulo')[:8]
        convocatorias = Convocatoria.objects.filter(
            Q(titulo__icontains=q) | Q(entidad_Convocante__icontains=q) | Q(estado__icontains=q)
        ).order_by('-fecha_publicacion')[:8]

        resultados = {
            'Facturas': [(f.numero_completo, reverse('facturacion:detalle_factura', args=[f.pk]), str(f.cliente.nombre)) for f in facturas],
            'Clientes': [(c.nombre, reverse('facturacion:detalle_cliente', args=[c.pk]), c.nif_cif) for c in clientes],
            'Gastos': [(f'{g.proveedor} - {g.fecha}', reverse('facturacion:lista_gastos') + f'?q={q}', f'{g.base_imponible} ?') for g in gastos],
            'Contratos': [(f'Contrato #{c.pk} - {c.inmueble.titulo}', reverse('alquileres:detalle_contrato', args=[c.pk]), c.get_estado_display()) for c in contratos],
            'Inmuebles': [(i.titulo, reverse('alquileres:lista_inmuebles') + f'?q={q}', i.direccion) for i in inmuebles],
            'Convocatorias': [(c.titulo, reverse('subvenciones:detalle_convocatoria', args=[c.pk]), c.entidad_Convocante) for c in convocatorias],
        }
        resultados = {k: v for k, v in resultados.items() if v}
        total = sum(len(v) for v in resultados.values())
    return render(request, 'usuarios/buscar_global.html', {'q': q, 'resultados': resultados, 'total': total})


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
        filtros = (
            Q(usuario__username__icontains=texto)
            | Q(campo_cambiado__icontains=texto)
            | Q(valor_nuevo__icontains=texto)
            | Q(valor_anterior__icontains=texto)
            | Q(modelo_afectado__icontains=texto)
            | Q(accion__icontains=texto)
        )
        registros_filtrados = registros.filter(filtros)
        if registros_filtrados.exists():
            registros = registros_filtrados
        else:
            import re
            m_hora = re.match(r'^(\d{1,2}):(\d{2})(?::(\d{2}))?$', texto.strip())
            m_fecha = re.match(r'^(\d{1,2})/(\d{1,2})/(\d{4})$', texto.strip())
            m_fecha_hora = re.match(r'^(\d{1,2})/(\d{1,2})/(\d{4})\s+(\d{1,2}):(\d{2})$', texto.strip())
            ids = None
            if m_hora or m_fecha or m_fecha_hora:
                candidatos = list(registros.values_list('id', 'fecha_hora')[:5000])
                ids = []
                for rid, fh in candidatos:
                    if not fh:
                        continue
                    local = timezone.localtime(fh)
                    if m_fecha_hora:
                        dd, mo, yy, hh, mm = m_fecha_hora.groups()
                        patron = f"{int(dd):02d}/{int(mo):02d}/{yy} {int(hh):02d}:{mm}"
                        if local.strftime('%d/%m/%Y %H:%M') == patron:
                            ids.append(rid)
                    elif m_fecha:
                        dd, mo, yy = m_fecha.groups()
                        if local.strftime('%d/%m/%Y') == f"{int(dd):02d}/{int(mo):02d}/{yy}":
                            ids.append(rid)
                    elif m_hora:
                        hh, mm = m_hora.group(1), m_hora.group(2)
                        if local.strftime('%H:%M').startswith(f"{int(hh):02d}:{mm}"):
                            ids.append(rid)
            if ids is not None:
                registros = registros.filter(id__in=ids)
            else:
                registros = registros_filtrados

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
                    asunto_sol = f'Nueva solicitud de alta: {solicitud.nombre} {solicitud.apellidos}'
                    EmailMessage(
                        subject=asunto_sol,
                        body=(
                            'Ha llegado una nueva solicitud de alta.\n\n'
                            f'Nombre: {solicitud.nombre} {solicitud.apellidos}\n'
                            f'Email: {solicitud.email}\n'
                            f'Telefono: {solicitud.telefono or "-"}\n'
                            f'Mensaje: {solicitud.mensaje or "-"}\n\n'
                            f'Revisala en: {request.build_absolute_uri(reverse("usuarios:solicitudes_alta"))}'
                        ),
                        from_email=settings.DEFAULT_FROM_EMAIL,
                        to=destinatarios,
                    ).send(fail_silently=True)
                    from .email_log import registrar_email
                    registrar_email(tipo='SOLICITUD', destinatarios=destinatarios, asunto=asunto_sol, estado='OK', usuario=request.user)
                except Exception as error:
                    try:
                        from .email_log import registrar_email
                        registrar_email(tipo='SOLICITUD', destinatarios=destinatarios, asunto=asunto_sol, estado='ERROR', error=str(error), usuario=request.user)
                    except Exception:
                        pass
            messages.success(request, 'Solicitud enviada. Te avisaremos por email cuando se revise.')
            return redirect('usuarios:login')
    else:
        form = SolicitudAltaForm()
    return render(request, 'usuarios/solicitar_alta.html', {'form': form})


@login_required
def solicitudes_alta(request):
    """Revision de solicitudes de alta (solo superusuario)."""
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
            usuario.set_unusable_password()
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

    qs = SolicitudAlta.objects.all()
    q = (request.GET.get('q') or '').strip()
    estado = request.GET.get('estado', 'PENDIENTE')
    if q:
        qs = qs.filter(
            Q(nombre__icontains=q) | Q(apellidos__icontains=q) |
            Q(email__icontains=q) | Q(telefono__icontains=q) | Q(mensaje__icontains=q)
        )
    if estado:
        qs = qs.filter(estado=estado)
    qs = qs.order_by('-creado_en')
    paginator = Paginator(qs, 10)
    solicitudes = paginator.get_page(request.GET.get('page'))
    return render(request, 'usuarios/solicitudes_alta.html', {
        'solicitudes': solicitudes,
        'q': q,
        'estado': estado,
        'estados': SolicitudAlta._meta.get_field('estado').choices,
        'total': paginator.count,
        'pendientes_count': SolicitudAlta.objects.filter(estado='PENDIENTE').count(),
    })

@login_required
def permisos_roles(request):
    if not request.user.es_superusuario:
        messages.error(request, 'Solo un superusuario puede ver esta p?gina.')
        return redirect('usuarios:dashboard')
    matriz = [
        ('Facturación (listados, detalle, crear/editar/borrar/exportar)', 'AUTONOMO / SUPER'),
        ('Alquileres (listados, detalle, crear/editar/borrar)', 'PROPIETARIO / SUPER'),
        ('Subvenciones (crear/editar/borrar)', 'AUTONOMO / PROPIETARIO / SUPER'),
        ('Copias de seguridad, auditoría, solicitudes, historial emails, permisos', 'SUPER'),
        ('2FA por email (opcional)', 'SUPER (activable en perfil)'),
    ]
    q = (request.GET.get('q') or '').strip().lower()
    if q:
        matriz = [m for m in matriz if q in m[0].lower() or q in m[1].lower()]
    paginator = Paginator(matriz, 10)
    pagina = paginator.get_page(request.GET.get('page'))
    return render(request, 'usuarios/permisos_roles.html', {'matriz': pagina, 'q': request.GET.get('q','').strip(), 'total': paginator.count})


@login_required
def ayuda_pdf(request):
    """Descarga un PDF con la guía de uso de la aplicación."""
    from io import BytesIO
    from django.http import HttpResponse
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib import colors
    from reportlab.lib.units import cm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, ListFlowable, ListItem, KeepTogether

    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=2*cm, rightMargin=2*cm, topMargin=2*cm, bottomMargin=2*cm)
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name='Titulo', parent=styles['Title'], fontSize=18, leading=22, spaceAfter=12, textColor=colors.HexColor('#1f4e79')))
    styles.add(ParagraphStyle(name='Seccion', parent=styles['Heading2'], fontSize=12, leading=14, spaceBefore=8, spaceAfter=6, textColor=colors.HexColor('#1f4e79')))
    styles.add(ParagraphStyle(name='Texto', parent=styles['Normal'], fontSize=9, leading=12, spaceAfter=4))
    styles.add(ParagraphStyle(name='Peq', parent=styles['Normal'], fontSize=8, leading=10, spaceAfter=2, textColor=colors.HexColor('#444444')))

    story = []
    story.append(Paragraph('Guía de uso - Gestión Autónomos', styles['Titulo']))
    story.append(Paragraph('Este documento explica de forma sencilla cómo funciona la aplicación y para qué sirve cada sección.', styles['Texto']))
    story.append(Spacer(1, 0.2*cm))

    secciones = [
        ('1. Acceso y usuarios', [
            'Iniciar sesión: puedes entrar con tu usuario o con tu email y tu contraseña.',
            '¿Has olvidado tu contraseña?: te envía un enlace por email para crear una nueva.',
            'Solicitar alta: un usuario nuevo puede enviar una solicitud; el superusuario la aprueba y se le envía un enlace para poner su contraseña.',
            'Mi Perfil Fiscal: revisa y completa tus datos fiscales (nombre, NIF, dirección, IRPF, IVA, etc.).',
            'Roles: AUTONOMO, PROPIETARIO y SUPERUSUARIO. El superusuario gestiona usuarios y opciones de administración.',
        ]),
        ('2. Dashboard', [
            'Muestra un resumen: facturas, gastos, ingresos, impuestos estimados y avisos.',
            'Incluye gráficos y vencimientos próximos para tener una visión rápida del negocio.',
        ]),
        ('3. Facturación', [
            'Facturas: crear, editar, ver detalle, marcar pagada/emitida y eliminar (pasa a papelera).',
            'El número de factura se genera automáticamente.',
            'Puedes registrar pagos por factura, duplicar una factura y exportar listados.',
            'Cada factura incluye un c?digo QR (en el detalle y en el PDF) con los datos/enlace de la factura.',
            'Presupuestos: se pueden crear como presupuesto y convertir en factura.',
            'Facturas recurrentes: plantillas que generan facturas automáticamente según la periodicidad (mensual/trimestral/anual). “Generar pendientes ahora” crea las que estén activas y vencidas.',
        ]),
        ('4. Gastos y clientes', [
            'Gastos: registra gastos con proveedor, fecha, categoría, base e IVA.',
            'Clientes: ficha con datos del cliente y su historial (facturas asociadas). La ficha incluye un QR de contacto (vCard).',
            'Ambos tienen búsqueda, filtros y paginación en los listados.',
        ]),
        ('5. Alquileres', [
            'Inmuebles: alta y gestión de propiedades.',
            'Contratos: vinculan inmueble e inquilino, con fechas y renta. Avisan de vencimientos.',
            'Al eliminar, pasan a la papelera (se pueden restaurar).',
        ]),
        ('6. Subvenciones', [
            'Convocatorias: registro de ayudas/subvenciones con organismo, plazo y estado.',
            'Sirve para controlar fechas límite y documentación.',
            'Al eliminar, pasan a la papelera.',
        ]),
        ('7. Herramientas fiscales', [
            'Estimador fiscal: calcula una estimación de impuestos según ingresos/gastos.',
            'Cashflow 90 días: previsión de cobros y pagos próximos.',
            'Libro registro IVA: resumen de IVA repercutido/soportado por trimestre y exportación.',
            'Calendario fiscal: fechas importantes y obligaciones.',
            'Conciliación bancaria: importa extracto CSV o Excel (.xlsx) y casa movimientos con facturas.',
        ]),
        ('8. Notificaciones y búsqueda', [
            'Notificaciones: avisos de facturas vencidas/por vencer, contratos y convocatorias. Se pueden marcar como leídas.',
            'Búsqueda global: busca en facturas, clientes, gastos, inmuebles, contratos y convocatorias desde un solo sitio.',
        ]),
        ('9. Papelera', [
            'Los elementos borrados no desaparecen al instante: van a la papelera.',
            'Restaurar: devuelve el elemento a su listado.',
            'Eliminar definitivamente: borra el registro de forma permanente.',
        ]),
        ('10. Administración (solo superusuario)', [
            'Copias de seguridad: envío de copia de la base de datos por email y destinatarios.',
            'Auditoría: registro de acciones realizadas en la aplicación.',
            'Solicitudes de alta: aprobar o rechazar solicitudes de nuevos usuarios.',
            'Historial de emails: registro de correos enviados por la aplicación.',
            'Permisos y roles: matriz informativa de permisos.',
            '2FA por email (opcional): código de verificación al iniciar sesión.',
        ]),
        ('11. Consejos generales', [
            'Los listados tienen búsqueda/filtros y paginación para trabajar con muchos registros.',
            'Los importes se muestran con 2 decimales.',
            'Si una pantalla no se actualiza tras un cambio, recarga con Ctrl+F5.',
        ]),
    ]

    for titulo, puntos in secciones:
        story.append(Paragraph(titulo, styles['Seccion']))
        items = [ListItem(Paragraph(punto, styles['Texto']), leftIndent=10) for punto in puntos]
        story.append(ListFlowable(items, bulletType='bullet', leftIndent=6, bulletFontSize=6))
        story.append(Spacer(1, 0.1*cm))

    story.append(Spacer(1, 0.3*cm))
    story.append(Paragraph('Gestión Autónomos - Documento generado desde la aplicación.', styles['Peq']))

    doc.build(story)
    buffer.seek(0)
    response = HttpResponse(buffer.getvalue(), content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="guia_uso_gestion_autonomos.pdf"'
    return response
