from django.contrib import messages
from django.contrib.auth.decorators import login_required
from usuarios.decorators import rol_requerido
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import render, get_object_or_404, redirect
from django.utils import timezone

from .models import Convocatoria, AlertaSubvencion


# ============================================================
# CONVOCATORIAS
# ============================================================

@login_required
def lista_convocatorias(request):
    from datetime import datetime
    from decimal import Decimal, InvalidOperation

    query = request.GET.get('q', '').strip()
    qs = Convocatoria.objects.filter(borrado=False)
    if query:
        condiciones = (
            Q(titulo__icontains=query)
            | Q(entidad_Convocante__icontains=query)
            | Q(requisitos__icontains=query)
            | Q(descripcion__icontains=query)
            | Q(estado__icontains=query)
            | Q(class_convocatoria__icontains=query)
        )
        try:
            importe = Decimal(query.replace(',', '.'))
            condiciones |= Q(importe_total=importe)
        except (InvalidOperation, ValueError):
            pass
        for formato in ('%d/%m/%Y', '%Y-%m-%d', '%d-%m-%Y'):
            try:
                fecha = datetime.strptime(query, formato).date()
            except ValueError:
                continue
            condiciones |= Q(fecha_limite_solicitud=fecha) | Q(fecha_publicacion=fecha)
            break
        qs = qs.filter(condiciones)
    qs = qs.order_by('-fecha_publicacion')
    paginator = Paginator(qs, 5)
    page = request.GET.get('page')
    convocatorias = paginator.get_page(page)
    return render(request, 'subvenciones/lista_convocatorias.html', {
        'convocatorias': convocatorias, 'query': query
    })


@login_required
@rol_requerido('AUTONOMO','PROPIETARIO')
def crear_convocatoria(request):
    from .forms import ConvocatoriaForm

    if request.method == 'POST':
        form = ConvocatoriaForm(request.POST)
        if form.is_valid():
            convocatoria = form.save()
            messages.success(request, f'Convocatoria {convocatoria.titulo} creada correctamente.')
            return redirect('subvenciones:lista_convocatorias')
    else:
        form = ConvocatoriaForm()
    return render(request, 'subvenciones/form_convocatoria.html', {'form': form, 'accion': 'Crear'})


@login_required
@rol_requerido('AUTONOMO','PROPIETARIO')
def editar_convocatoria(request, pk):
    from .forms import ConvocatoriaForm

    convocatoria = get_object_or_404(Convocatoria, pk=pk, borrado=False)
    if request.method == 'POST':
        form = ConvocatoriaForm(request.POST, instance=convocatoria)
        if form.is_valid():
            form.save()
            messages.success(request, f'Convocatoria {convocatoria.titulo} actualizada correctamente.')
            return redirect('subvenciones:detalle_convocatoria', pk=convocatoria.pk)
    else:
        form = ConvocatoriaForm(instance=convocatoria)
    return render(request, 'subvenciones/form_convocatoria.html', {'form': form, 'accion': 'Editar'})


@login_required
def detalle_convocatoria(request, pk):
    convocatoria = get_object_or_404(Convocatoria, pk=pk, borrado=False)
    return render(request, 'subvenciones/detalle_convocatoria.html', {'convocatoria': convocatoria})


# ============================================================
# ALERTAS
# ============================================================

@login_required
def lista_alertas(request):
    from datetime import datetime

    query = request.GET.get('q', '').strip()
    qs = AlertaSubvencion.objects.filter(usuario=request.user)
    if query:
        condiciones = Q(titulo__icontains=query) | Q(descripcion__icontains=query)
        for formato in ('%d/%m/%Y', '%Y-%m-%d', '%d-%m-%Y'):
            try:
                fecha = datetime.strptime(query, formato).date()
            except ValueError:
                continue
            condiciones |= Q(fecha_alerta=fecha)
            break
        qs = qs.filter(condiciones)
    qs = qs.order_by('-fecha_alerta')
    paginator = Paginator(qs, 5)
    page = request.GET.get('page')
    alertas = paginator.get_page(page)
    return render(request, 'subvenciones/lista_alertas.html', {
        'alertas': alertas, 'query': query
    })


# ============================================================
# WHATSAPP BUSINESS INTEGRATION
# ============================================================

@login_required
def plantillas_whatsapp(request):
    """Vista para gestionar plantillas de mensajes WhatsApp."""
    from .models import WhatsAppTemplate

    qs = WhatsAppTemplate.objects.filter(activa=True)
    query = request.GET.get('q', '')
    if query:
        qs = qs.filter(Q(nombre__icontains=query) | Q(contenido__icontains=query))
    qs = qs.order_by('nombre')
    paginator = Paginator(qs, 10)
    page = request.GET.get('page')
    plantillas = paginator.get_page(page)
    return render(request, 'subvenciones/plantillas_whatsapp.html', {
        'plantillas': plantillas, 'query': query
    })


@login_required
def crear_plantilla_whatsapp(request):
    """Vista para crear una nueva plantilla WhatsApp."""
    from .models import WhatsAppTemplate

    if request.method == 'POST':
        nombre = request.POST.get('nombre')
        descripcion = request.POST.get('descripcion')
        contenido = request.POST.get('contenido')
        variables = request.POST.get('variables', '').split(',')

        WhatsAppTemplate.objects.create(
            nombre=nombre,
            descripcion=descripcion,
            contenido=contenido,
            variables=[v.strip() for v in variables if v.strip()],
        )
        messages.success(request, 'Plantilla creada correctamente.')
        return redirect('subvenciones:plantillas_whatsapp')
    return render(request, 'subvenciones/form_plantilla_whatsapp.html', {'accion': 'Crear'})


@login_required
def enviar_whatsapp(request):
    """
    Vista para enviar un mensaje WhatsApp usando una plantilla.
    En un caso real se integraría con la API de Meta Business.
    Por ahora, simula el envío guardando el historial y enviando por email.
    """
    from .models import WhatsAppTemplate, AlertaSubvencion

    if request.method == 'POST':
        template_id = request.POST.get('template_id')
        destino = request.POST.get('destino')  # email o teléfono
        variables = {}

        # Extraer variables del formulario
        for key in ['nombre', 'apellido', 'factura', 'monto', 'fecha',
                     'contrato', 'vencimiento', 'entidad', 'enlace']:
            val = request.POST.get(f'var_{key}', '')
            if val:
                variables[key] = val

        try:
            template = WhatsAppTemplate.objects.get(id=template_id, activa=True)
            mensaje_formateado = template.formatear(**variables)

            # Simular envío: crear una alerta con el mensaje enviado
            # y "enviar" por email como fallback
            asunto = f'WhatsApp enviado a {destino}'
            mensaje_email = f"""
            Plantilla: {template.nombre}
            Destino: {destino}
            Variables: {variables}
            Mensaje formateado:
            {mensaje_formateado}
            """
            
            # En un caso real aquí iría la integración con:
            # - Meta Business API
            # - Twilio WhatsApp API
            # - Proveedor de SMS/WA autorizado
            
            messages.success(request, f'Mensaje WhatsApp simulado enviado a {destino}')
            # Guardar historial simplificado creando una alerta
            AlertaSubvencion.objects.create(
                usuario=request.user,
                titulo=f'Mensaje WhatsApp: {template.nombre}',
                descripcion=mensaje_email,
                leida=False,
            )

        except WhatsAppTemplate.DoesNotExist:
            messages.error(request, 'Plantilla no encontrada o inactiva.')

    plantillas = WhatsAppTemplate.objects.filter(activa=True)
    return render(request, 'subvenciones/plantillas_whatsapp.html', {
        'plantillas': plantillas,
        'enviando': True,
    })

@login_required
@rol_requerido('AUTONOMO','PROPIETARIO')
def eliminar_convocatoria(request, pk):
    convocatoria = get_object_or_404(Convocatoria, pk=pk, borrado=False)
    if request.method == 'POST':
        convocatoria.borrado = True
        convocatoria.borrado_en = timezone.now()
        convocatoria.save(update_fields=['borrado', 'borrado_en'])
        messages.success(request, 'Convocatoria movida a la papelera.')
        return redirect('subvenciones:lista_convocatorias')
    return render(request, 'facturacion/confirmar_eliminar.html', {'objeto': convocatoria, 'tipo': 'convocatoria'})
