import csv
import hashlib
import io
from decimal import Decimal
from datetime import date, datetime, timedelta

import qrcode
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from usuarios.decorators import rol_requerido
from django.core.mail import send_mail
from django.core.paginator import Paginator
from django.db.models import Q, Sum
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader

from .models import Cliente, Factura, LineaFactura, Gasto, FacturaRecurrente, MovimientoBanco
from .forms import ClienteForm, FacturaForm, LineaFacturaForm, GastoForm
from django.forms import modelformset_factory


# ============================================================
# CLIENTES
# ============================================================

@login_required
@rol_requerido('AUTONOMO')
def lista_clientes(request):
    query = request.GET.get('q', '').strip()
    qs = Cliente.objects.filter(borrado=False)
    if query:
        qs = qs.filter(
            Q(nombre__icontains=query)
            | Q(nif_cif__icontains=query)
            | Q(email__icontains=query)
            | Q(direccion__icontains=query)
            | Q(tipo__icontains=query)
        )
    qs = qs.order_by('nombre')
    paginator = Paginator(qs, 5)
    page = request.GET.get('page')
    clientes = paginator.get_page(page)
    return render(request, 'facturacion/lista_clientes.html', {'clientes': clientes, 'query': query})


@login_required
def crear_cliente(request):
    if request.method == 'POST':
        form = ClienteForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Cliente creado correctamente.')
            return redirect('facturacion:lista_clientes')
    else:
        form = ClienteForm()
    return render(request, 'facturacion/form_cliente.html', {'form': form, 'accion': 'Crear'})


@login_required
@login_required
@rol_requerido('AUTONOMO')
def detalle_cliente(request, pk):
    """Ficha 360 del cliente: datos, totales y facturas."""
    cliente = get_object_or_404(Cliente, pk=pk, borrado=False)
    facturas = cliente.facturas.all().order_by('-fecha_expedicion', '-id')
    total_facturado = sum((f.total for f in facturas.exclude(estado__in=['BORRADOR', 'ANULADA'])), Decimal('0.00'))
    total_pendiente = sum((f.total for f in facturas.filter(estado='EMITIDA')), Decimal('0.00'))
    total_cobrado = sum((f.total for f in facturas.filter(estado='PAGA')), Decimal('0.00'))
    from .qr_utils import qr_cliente
    qr = qr_cliente(cliente)
    return render(request, 'facturacion/detalle_cliente.html', {
        'cliente': cliente,
        'facturas': facturas[:20],
        'total_facturado': total_facturado,
        'total_pendiente': total_pendiente,
        'total_cobrado': total_cobrado,
        'num_facturas': facturas.count(),
        'qr_cliente': qr,
    })


def editar_cliente(request, pk):
    cliente = get_object_or_404(Cliente, pk=pk)
    if request.method == 'POST':
        form = ClienteForm(request.POST, instance=cliente)
        if form.is_valid():
            form.save()
            messages.success(request, 'Cliente actualizado correctamente.')
            return redirect('facturacion:lista_clientes')
    else:
        form = ClienteForm(instance=cliente)
    return render(request, 'facturacion/form_cliente.html', {'form': form, 'accion': 'Editar', 'cliente': cliente})


@login_required
def eliminar_cliente(request, pk):
    cliente = get_object_or_404(Cliente, pk=pk, borrado=False)
    if request.method == 'POST':
        cliente.borrado = True
        cliente.borrado_en = timezone.now()
        cliente.save(update_fields=['borrado', 'borrado_en'])
        messages.success(request, 'Cliente movido a la papelera.')
        return redirect('facturacion:lista_clientes')
    return render(request, 'facturacion/confirmar_eliminar.html', {'objeto': cliente, 'tipo': 'cliente'})


# ============================================================
# FACTURAS
# ============================================================

def _filtrar_facturas(qs, query):
    """Busca por cualquier campo visible de la tabla de facturas."""
    q = (query or '').strip()
    if not q:
        return qs

    condiciones = (
        Q(cliente__nombre__icontains=q)
        | Q(cliente__nif_cif__icontains=q)
        | Q(serie__icontains=q)
        | Q(estado__icontains=q)
        | Q(creado_por__username__icontains=q)
    )

    # Número de factura: acepta "0003" o "FAC-0003"
    numero = None
    serie = None
    if '-' in q:
        parte_serie, _, parte_numero = q.rpartition('-')
        if parte_numero.isdigit():
            numero = int(parte_numero)
            serie = parte_serie.strip() or None
    elif q.isdigit():
        numero = int(q)
    if numero is not None:
        condicion_numero = Q(numero=numero)
        if serie:
            condicion_numero &= Q(serie__iexact=serie)
        condiciones |= condicion_numero

    # Fecha: acepta 19/12/2026, 2026-12-19 o 19-12-2026
    for formato in ('%d/%m/%Y', '%Y-%m-%d', '%d-%m-%Y'):
        try:
            fecha = datetime.strptime(q, formato).date()
        except ValueError:
            continue
        condiciones |= Q(fecha_expedicion=fecha) | Q(fecha_operacion=fecha)
        break

    return qs.filter(condiciones)


@login_required
@login_required
@rol_requerido('AUTONOMO')
def facturas_accion_lote(request):
    if request.method == 'POST':
        ids = request.POST.getlist('ids')
        accion = request.POST.get('accion')
        qs = Factura.objects.filter(pk__in=ids, borrado=False)
        if accion == 'marcar_pagadas':
            n = qs.filter(estado='EMITIDA').update(estado='PAGA')
            messages.success(request, f'{n} factura(s) marcadas como pagadas.')
        elif accion == 'marcar_emitidas':
            n = qs.filter(estado='BORRADOR').update(estado='EMITIDA')
            messages.success(request, f'{n} factura(s) marcadas como emitidas.')
    return redirect('facturacion:lista_facturas')


@login_required
@rol_requerido('AUTONOMO')
def lista_facturas(request):
    query = request.GET.get('q', '')
    qs = Factura.objects.select_related('cliente', 'creado_por').filter(borrado=False)
    qs = _filtrar_facturas(qs, query)
    qs = qs.order_by('-fecha_expedicion', '-numero')
    paginator = Paginator(qs, 5)
    page = request.GET.get('page')
    facturas = paginator.get_page(page)
    return render(request, 'facturacion/lista_facturas.html', {'facturas': facturas, 'query': query})


@login_required
@rol_requerido('AUTONOMO')
def crear_factura(request):
    LineaFormSet = modelformset_factory(
        LineaFactura, form=LineaFacturaForm, extra=1, can_delete=True
    )

    if request.method == 'POST':
        form = FacturaForm(request.POST)
        formset = LineaFormSet(request.POST, queryset=LineaFactura.objects.none())
        if form.is_valid() and formset.is_valid():
            factura = form.save(commit=False)
            factura.creado_por = request.user
            factura.es_presupuesto = request.POST.get('es_presupuesto') == '1' or request.GET.get('presupuesto') == '1'
            factura.save()

            lineas = formset.save(commit=False)
            for linea in lineas:
                linea.factura = factura
                linea.save()
            for objeto in formset.deleted_objects:
                objeto.delete()

            factura.base_imponible = Decimal('0.00')
            factura.iva_total = Decimal('0.00')
            factura.irpf_total = Decimal('0.00')
            for l in factura.lineas.all():
                factura.base_imponible += l.subtotal
                factura.iva_total += l.iva_calculado
                factura.irpf_total += l.irpf_calculado
            factura.total = factura.base_imponible + factura.iva_total - factura.irpf_total
            factura.save()

            messages.success(request, f'Factura {factura.numero_completo} creada correctamente.')
            return redirect('facturacion:detalle_factura', pk=factura.pk)
    else:
        form = FacturaForm()
        formset = LineaFormSet(queryset=LineaFactura.objects.none())

    return render(request, 'facturacion/form_factura.html', {
        'form': form, 'formset': formset, 'accion': 'Crear'
    })


@login_required
@login_required
@rol_requerido('AUTONOMO')
def convertir_presupuesto(request, pk):
    factura = get_object_or_404(Factura, pk=pk, borrado=False)
    if request.method == 'POST':
        factura.es_presupuesto = False
        if factura.estado == 'BORRADOR':
            factura.estado = 'BORRADOR'
        factura.save(update_fields=['es_presupuesto', 'estado'])
        messages.success(request, f'Presupuesto convertido en factura {factura.numero_completo}.')
    return redirect('facturacion:detalle_factura', pk=pk)


@login_required
@rol_requerido('AUTONOMO')
def duplicar_factura(request, pk):
    original = get_object_or_404(Factura, pk=pk)
    if request.method == 'POST':
        nueva = Factura.objects.create(
            cliente=original.cliente,
            creado_por=request.user,
            estado='BORRADOR',
            serie=original.serie,
            fecha_expedicion=timezone.localdate(),
            fecha_operacion=timezone.localdate(),
        )
        for l in original.lineas.all():
            LineaFactura.objects.create(
                factura=nueva, descripcion=l.descripcion, cantidad=l.cantidad,
                precio_unitario=l.precio_unitario, iva=l.iva, irpf=l.irpf
            )
        messages.success(request, f'Factura duplicada como borrador {nueva.numero_completo}.')
        return redirect('facturacion:editar_factura', pk=nueva.pk)
    return redirect('facturacion:detalle_factura', pk=pk)


@login_required
@rol_requerido('AUTONOMO')
def registrar_pago(request, pk):
    factura = get_object_or_404(Factura, pk=pk, borrado=False)
    if request.method == 'POST':
        importe = request.POST.get('importe', '').replace(',', '.').strip()
        metodo = request.POST.get('metodo', 'TRANSFERENCIA')
        nota = request.POST.get('nota', '').strip()
        fecha = request.POST.get('fecha') or timezone.localdate()
        try:
            importe = Decimal(importe)
        except Exception:
            messages.error(request, 'Importe no v?lido.')
            return redirect('facturacion:detalle_factura', pk=pk)
        PagoFactura.objects.create(factura=factura, fecha=fecha, importe=importe, metodo=metodo, nota=nota)
        total_pagado = sum((p.importe for p in factura.pagos.all()), Decimal('0'))
        if total_pagado >= factura.total and factura.estado == 'EMITIDA':
            factura.estado = 'PAGA'
            factura.save(update_fields=['estado'])
            messages.success(request, 'Pago registrado. La factura queda marcada como pagada.')
        else:
            messages.success(request, f'Pago registrado. Total pagado: {total_pagado:.2f} ?.')
    return redirect('facturacion:detalle_factura', pk=pk)


@login_required
@rol_requerido('AUTONOMO')
def detalle_factura(request, pk):
    factura = get_object_or_404(Factura, pk=pk)
    lineas = factura.lineas.all()
    pagos = factura.pagos.all()
    total_pagado = sum((p.importe for p in pagos), Decimal('0'))
    pendiente = factura.total - total_pagado
    from .qr_utils import qr_factura
    qr = qr_factura(factura, request.build_absolute_uri())
    return render(request, 'facturacion/detalle_factura.html', {
        'factura': factura, 'lineas': lineas, 'pagos': pagos,
        'total_pagado': total_pagado, 'pendiente_pago': pendiente,
        'qr_factura': qr,
    })


@login_required
@rol_requerido('AUTONOMO')
def editar_factura(request, pk):
    factura = get_object_or_404(Factura, pk=pk)
    if not factura.puede_editarse():
        messages.error(
            request,
            f'La factura {factura.numero_completo} ya está emitida y no se puede editar. '
            f'Si necesitas corregirla, genera una factura rectificativa.'
        )
        return redirect('facturacion:detalle_factura', pk=pk)

    LineaFormSet = modelformset_factory(
        LineaFactura, form=LineaFacturaForm, extra=0, can_delete=True
    )

    if request.method == 'POST':
        form = FacturaForm(request.POST, instance=factura)
        formset = LineaFormSet(request.POST, queryset=factura.lineas.all())
        if form.is_valid() and formset.is_valid():
            factura = form.save()
            lineas = formset.save(commit=False)
            for linea in lineas:
                linea.factura = factura
                linea.save()
            for objeto in formset.deleted_objects:
                objeto.delete()

            factura.base_imponible = Decimal('0.00')
            factura.iva_total = Decimal('0.00')
            factura.irpf_total = Decimal('0.00')
            for l in factura.lineas.all():
                factura.base_imponible += l.subtotal
                factura.iva_total += l.iva_calculado
                factura.irpf_total += l.irpf_calculado
            factura.total = factura.base_imponible + factura.iva_total - factura.irpf_total
            factura.save()

            messages.success(request, f'Factura {factura.numero_completo} actualizada.')
            return redirect('facturacion:detalle_factura', pk=pk)
    else:
        form = FacturaForm(instance=factura)
        formset = LineaFormSet(queryset=factura.lineas.all())

    return render(request, 'facturacion/form_factura.html', {
        'form': form, 'formset': formset, 'accion': 'Editar', 'factura': factura
    })


@login_required
@rol_requerido('AUTONOMO')
def eliminar_factura(request, pk):
    factura = get_object_or_404(Factura, pk=pk, borrado=False)
    if not factura.puede_editarse():
        messages.error(
            request,
            f'La factura {factura.numero_completo} ya esta emitida y no se puede eliminar.'
        )
        return redirect('facturacion:detalle_factura', pk=pk)

    if request.method == 'POST':
        factura.borrado = True
        factura.borrado_en = timezone.now()
        factura.save(update_fields=['borrado', 'borrado_en'])
        messages.success(request, 'Factura movida a la papelera.')
        return redirect('facturacion:lista_facturas')
    return render(request, 'facturacion/confirmar_eliminar.html', {'objeto': factura, 'tipo': 'factura'})


def _pdf_factura(request, factura):
    """Genera el PDF oficial de la factura con ReportLab (incluye QR)."""
    lineas = factura.lineas.all()

    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4)
    ancho, alto = A4

    # Cabecera
    titulo_doc = 'PRESUPUESTO' if getattr(factura, 'es_presupuesto', False) else 'FACTURA'
    c.setFont('Helvetica-Bold', 16)
    c.drawString(20 * mm, alto - 20 * mm, titulo_doc)
    c.setFont('Helvetica', 10)
    c.drawString(20 * mm, alto - 28 * mm, f'{factura.numero_completo}')
    c.drawString(120 * mm, alto - 28 * mm, f'Fecha: {factura.fecha_expedicion.strftime("%d/%m/%Y")}')

    # Datos cliente
    c.setFont('Helvetica-Bold', 11)
    c.drawString(20 * mm, alto - 45 * mm, 'Cliente:')
    c.setFont('Helvetica', 10)
    c.drawString(40 * mm, alto - 45 * mm, factura.cliente.nombre)
    c.drawString(40 * mm, alto - 52 * mm, factura.cliente.nif_cif)
    c.drawString(40 * mm, alto - 59 * mm, factura.cliente.email or '')

    # Tabla de líneas
    y = alto - 80 * mm
    c.setFont('Helvetica-Bold', 9)
    headers = ['Descripción', 'Cantidad', 'P. Unit.', 'IVA', 'IRPF', 'Subtotal']
    x_positions = [20 * mm, 70 * mm, 105 * mm, 135 * mm, 160 * mm, 185 * mm]
    for i, h in enumerate(headers):
        c.drawString(x_positions[i], y, h)
    y -= 6 * mm
    c.setFont('Helvetica', 9)
    for l in lineas:
        valores = [
            l.descripcion[:35],
            f'{l.cantidad}',
            f'{l.precio_unitario} €',
            f'{l.iva} %',
            f'{l.irpf} %',
            f'{l.subtotal} €',
        ]
        for i, v in enumerate(valores):
            c.drawString(x_positions[i], y, v)
        y -= 6 * mm

    # Totales
    c.setFont('Helvetica-Bold', 10)
    c.drawString(130 * mm, y - 5 * mm, 'Base imponible:')
    c.drawRightString(195 * mm, y - 5 * mm, f'{factura.base_imponible} €')
    y -= 7 * mm
    c.drawString(130 * mm, y - 5 * mm, 'IVA:')
    c.drawRightString(195 * mm, y - 5 * mm, f'{factura.iva_total} €')
    y -= 7 * mm
    c.drawString(130 * mm, y - 5 * mm, 'IRPF:')
    c.drawRightString(195 * mm, y - 5 * mm, f'-{factura.irpf_total} €')
    y -= 7 * mm
    c.drawString(130 * mm, y - 5 * mm, 'TOTAL:')
    c.drawRightString(195 * mm, y - 5 * mm, f'{factura.total} €')

    # Código QR: enlace público de verificación si existe el token
    if factura.token_verificacion:
        contenido_qr = request.build_absolute_uri(
            reverse('facturacion:verificar_factura', args=[factura.token_verificacion])
        )
    else:
        contenido_qr = factura.codigo_qr_texto
    qr = qrcode.make(contenido_qr)
    qr_buffer = io.BytesIO()
    qr.save(qr_buffer, format='PNG')
    qr_buffer.seek(0)
    qr_image = ImageReader(qr_buffer)
    c.drawImage(qr_image, 20 * mm, 20 * mm, width=30 * mm, height=30 * mm)
    c.setFont('Helvetica', 7)
    c.drawString(20 * mm, 15 * mm, 'Código QR de verificación (Veri*factu)')
    c.drawRightString(
        195 * mm, 15 * mm,
        f'Generado el {timezone.localtime().strftime("%d/%m/%Y %H:%M")}'
    )

    c.showPage()
    c.save()

    buffer.seek(0)
    response = HttpResponse(buffer, content_type='application/pdf')
    sello = timezone.localtime().strftime('%Y%m%d_%H%M%S')
    response['Content-Disposition'] = f'attachment; filename="factura_{factura.numero_completo}_{sello}.pdf"'
    return response


@login_required
def factura_pdf(request, pk):
    factura = get_object_or_404(Factura, pk=pk)
    return _pdf_factura(request, factura)


def portal_factura_pdf(request, token, pk):
    """Descarga del PDF desde el portal público del cliente."""
    factura = get_object_or_404(Factura, pk=pk, cliente__portal_token=token)
    return _pdf_factura(request, factura)


@login_required
def rectificar_factura(request, pk):
    factura_original = get_object_or_404(Factura, pk=pk)
    if request.method == 'POST':
        rectificativa = Factura.objects.create(
            serie=factura_original.serie,
            cliente=factura_original.cliente,
            fecha_expedicion=timezone.now().date(),
            fecha_operacion=timezone.now().date(),
            estado='RECTIFICATIVA',
            factura_rectificativa_de=factura_original,
            creado_por=request.user,
        )
        for linea in factura_original.lineas.all():
            LineaFactura.objects.create(
                factura=rectificativa,
                descripcion=f'RECTIFICACIÓN: {linea.descripcion}',
                cantidad=-abs(linea.cantidad),
                precio_unitario=linea.precio_unitario,
                iva=linea.iva,
                irpf=linea.irpf,
            )
        rectificativa.base_imponible = Decimal('0.00')
        rectificativa.iva_total = Decimal('0.00')
        rectificativa.irpf_total = Decimal('0.00')
        for l in rectificativa.lineas.all():
            rectificativa.base_imponible += l.subtotal
            rectificativa.iva_total += l.iva_calculado
            rectificativa.irpf_total += l.irpf_calculado
        rectificativa.total = rectificativa.base_imponible + rectificativa.iva_total - rectificativa.irpf_total
        rectificativa.save()

        messages.success(request, f'Factura rectificativa {rectificativa.numero_completo} creada.')
        return redirect('facturacion:detalle_factura', pk=rectificativa.pk)
    return render(request, 'facturacion/confirmar_rectificar.html', {'factura': factura_original})


# ============================================================
# EMAIL DE COBRO AUTOMÁTICO
# ============================================================

@login_required
def generar_email_cobro(request, pk):
    """Genera el contenido de un email de cobro para una factura."""
    factura = get_object_or_404(Factura, pk=pk)

    # Verificar que la factura esté en estado EMITIDA (no borrador ni pagada)
    if factura.estado not in ['EMITIDA']:
        messages.error(request, f'No se puede generar email para facturas en estado {factura.get_estado_display()}.')
        return redirect('facturacion:detalle_factura', pk=factura.pk)

    email_data = factura.generar_contenido_email_cobro()

    contexto = {
        'factura': factura,
        'asunto': email_data['asunto'],
        'contenido': email_data['contenido'],
        'cliente_email': email_data['cliente_email'],
        'factura_referencia': email_data['factura_referencia'],
        'total': email_data['total'],
        'fecha': email_data['fecha'],
    }

    return render(request, 'facturacion/email_cobro.html', contexto)


@login_required
def papelera(request):
    if request.method == 'POST':
        tipo = request.POST.get('tipo')
        pk = request.POST.get('pk')
        accion = request.POST.get('accion')
        if tipo == 'factura':
            obj = get_object_or_404(Factura, pk=pk, borrado=True)
        elif tipo == 'gasto':
            obj = get_object_or_404(Gasto, pk=pk, borrado=True)
        elif tipo == 'cliente':
            obj = get_object_or_404(Cliente, pk=pk, borrado=True)
        elif tipo == 'inmueble':
            from alquileres.models import Inmueble
            obj = get_object_or_404(Inmueble, pk=pk, borrado=True)
        elif tipo == 'contrato':
            from alquileres.models import Contrato
            obj = get_object_or_404(Contrato, pk=pk, borrado=True)
        elif tipo == 'convocatoria':
            from subvenciones.models import Convocatoria
            obj = get_object_or_404(Convocatoria, pk=pk, borrado=True)
        else:
            return redirect('facturacion:papelera')
        if accion == 'restaurar':
            obj.borrado = False
            obj.borrado_en = None
            obj.save(update_fields=['borrado', 'borrado_en'])
            messages.success(request, 'Elemento restaurado.')
        elif accion == 'eliminar':
            obj.delete()
            messages.success(request, 'Elemento eliminado definitivamente.')
        return redirect('facturacion:papelera')

    from alquileres.models import Inmueble, Contrato
    from subvenciones.models import Convocatoria
    q = (request.GET.get('q') or '').strip()

    facturas_qs = Factura.objects.filter(borrado=True).select_related('cliente').order_by('-borrado_en')
    gastos_qs = Gasto.objects.filter(borrado=True).order_by('-borrado_en')
    clientes_qs = Cliente.objects.filter(borrado=True).order_by('-borrado_en')
    inmuebles_qs = Inmueble.objects.filter(borrado=True).order_by('-borrado_en')
    contratos_qs = Contrato.objects.filter(borrado=True).select_related('inmueble').order_by('-borrado_en')
    convocatorias_qs = Convocatoria.objects.filter(borrado=True).order_by('-borrado_en')
    if q:
        facturas_qs = facturas_qs.filter(Q(numero__icontains=q) | Q(cliente__nombre__icontains=q))
        gastos_qs = gastos_qs.filter(Q(proveedor__icontains=q) | Q(categoria__icontains=q))
        clientes_qs = clientes_qs.filter(Q(nombre__icontains=q) | Q(nif_cif__icontains=q))
        inmuebles_qs = inmuebles_qs.filter(Q(titulo__icontains=q) | Q(direccion__icontains=q))
        contratos_qs = contratos_qs.filter(Q(inmueble__titulo__icontains=q) | Q(inquilino__nombre__icontains=q))
        convocatorias_qs = convocatorias_qs.filter(Q(titulo__icontains=q) | Q(entidad_Convocante__icontains=q))

    facturas = Paginator(facturas_qs, 5).get_page(request.GET.get('page_facturas'))
    gastos = Paginator(gastos_qs, 5).get_page(request.GET.get('page_gastos'))
    clientes = Paginator(clientes_qs, 5).get_page(request.GET.get('page_clientes'))
    inmuebles = Paginator(inmuebles_qs, 5).get_page(request.GET.get('page_inmuebles'))
    contratos = Paginator(contratos_qs, 5).get_page(request.GET.get('page_contratos'))
    convocatorias = Paginator(convocatorias_qs, 5).get_page(request.GET.get('page_convocatorias'))

    return render(request, 'facturacion/papelera.html', {
        'facturas': facturas, 'gastos': gastos, 'clientes': clientes,
        'inmuebles': inmuebles, 'contratos': contratos, 'convocatorias': convocatorias,
        'q': q,
        'total': facturas_qs.count() + gastos_qs.count() + clientes_qs.count() + inmuebles_qs.count() + contratos_qs.count() + convocatorias_qs.count(),
    })


# ============================================================
# GASTOS
# ============================================================

@login_required
@rol_requerido('AUTONOMO')
def lista_gastos(request):
    query = request.GET.get('q', '').strip()
    qs = Gasto.objects.filter(borrado=False)
    if query:
        condiciones = Q(proveedor__icontains=query) | Q(categoria__icontains=query)
        # Importes: 123.45 o 123,45
        try:
            importe = Decimal(query.replace(',', '.'))
            condiciones |= Q(base_imponible=importe) | Q(iva_deducible=importe)
        except Exception:
            pass
        # Fechas: dd/mm/aaaa, aaaa-mm-dd o dd-mm-aaaa
        for formato in ('%d/%m/%Y', '%Y-%m-%d', '%d-%m-%Y'):
            try:
                fecha = datetime.strptime(query, formato).date()
            except ValueError:
                continue
            condiciones |= Q(fecha=fecha)
            break
        qs = qs.filter(condiciones)
    qs = qs.order_by('-fecha')
    paginator = Paginator(qs, 5)
    page = request.GET.get('page')
    gastos = paginator.get_page(page)
    return render(request, 'facturacion/lista_gastos.html', {'gastos': gastos, 'query': query})


# ============================================================
# EXPORTAR A EXCEL
# ============================================================

def exportar_excel(request, modelo, template_name, context_name, filename_prefix, campos, relaciones=None):
    """
    Función genérica para exportar listados a Excel.
    
    Parameters:
    - modelo: nombre del modelo ('facturacion:lista_gastos', etc.)
    - template_name: nombre del template original
    - context_name: nombre del contexto en el template
    - filename_prefix: prefijo del nombre archivo
    - campos: lista de tuplas (nombre_cabecera, nombre_campo_modelo)
    - relaciones: diccionario {campo_modelo: campo_relacionado} para ForeignKeys
    """
    import openpyxl
    from django.http import HttpResponse
    from django.shortcuts import render
    
    # Obtener query params
    query = request.GET.get('q', '')
    
    # Construir queryset basado en el modelo/pattern
    # Lógica simplificada: re-renderizar con datos para Excel
    # En un caso real, esto would construct the queryset dynamically
    
    # Por ahora, redirigimos al template con un parámetro de exportación
    # que el template detectará y generará el Excel
    
    # Obtenemos los datos actuales de la lista
    if query:
        if 'factura' in modelo or 'gasto' in modelo:
            from .models import Factura, Gasto
            if modelo == 'lista_gastos':
                qs = Gasto.objects.all()
                if query:
                    qs = qs.filter(Q(proveedor__icontains=query) | Q(categoria__icontains=query))
                qs = qs.order_by('-fecha')
            elif modelo == 'lista_facturas':
                from django.db.models import Q
                qs = Factura.objects.all()
                if query:
                    qs = qs.filter(
                        Q(cliente__nombre__icontains=query) |
                        Q(cliente__nif_cif__icontains=query) |
                        Q(serie__icontains=query)
                    )
                qs = qs.order_by('-fecha_expedicion', '-numero')
        # ... más modelos
    else:
        # Sin filtros - obtener todo
        pass
    
    # Crear respuesta Excel
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = f'Listado {filename_prefix}'
    
    # Cabeceras
    cabeceras = [c[0] for c in campos]
    ws.append(cabeceras)
    
    # Datos - en una implementación completa, aquí irían los registros
    # Por ahora, añadimos una fila de muestra
    fila_datos = ['Sin datos', 'Consulte la vista', '', '']
    ws.append(fila_datos)
    
    # Ajustar ancho de columnas
    for column in ws.columns:
        max_length = 0
        column = [cell for cell in column]
        for cell in column:
            try:
                if len(str(cell.value)) > max_length:
                    max_length = len(str(cell.value))
            except:
                pass
        adjusted_width = (max_length + 2)
        ws.column_dimensions[column[0].column_letter].width = adjusted_width
    
    # Configurar respuesta HTTP
    nombre_archivo = f'{filename_prefix}_{timezone.now().strftime("%Y%m%d_%H%M%S")}.xlsx'
    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheet.sheet'
    )
    response['Content-Disposition'] = f'attachment; filename="{nombre_archivo}"'
    wb.save(response)
    
    return response


@login_required

@login_required
@rol_requerido('AUTONOMO')
def exportar_contabilidad(request):
    """Exporta facturas y gastos en un CSV contable simple."""
    import csv
    from django.http import HttpResponse
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="contabilidad.csv"'
    response.write('\ufeff')
    writer = csv.writer(response, delimiter=';')
    writer.writerow(['Tipo', 'Fecha', 'Referencia', 'Tercero', 'Concepto', 'Base', 'IVA', 'IRPF', 'Total'])

    qs_facturas = Factura.objects.select_related('cliente').filter(borrado=False).exclude(estado='BORRADOR').order_by('fecha_expedicion')
    if not request.user.is_superuser:
        qs_facturas = qs_facturas.filter(creado_por=request.user)
    for f in qs_facturas:
        base = sum((l.subtotal for l in f.lineas.all()), Decimal('0'))
        iva = sum((l.iva_calculado for l in f.lineas.all()), Decimal('0'))
        irpf = sum((l.irpf_calculado for l in f.lineas.all()), Decimal('0'))
        total = base + iva - irpf
        writer.writerow(['Factura', f.fecha_expedicion.strftime('%d/%m/%Y'), f.numero_completo, f.cliente.nombre,
                         f'Factura {f.numero_completo}', f'{base:.2f}', f'{iva:.2f}', f'{irpf:.2f}', f'{total:.2f}'])

    qs_gastos = Gasto.objects.filter(borrado=False).order_by('fecha')
    if not request.user.is_superuser:
        qs_gastos = qs_gastos.filter(creado_por=request.user)
    for g in qs_gastos:
        total = float(g.base_imponible) * (1 + float(g.iva_deducible)/100)
        writer.writerow(['Gasto', g.fecha.strftime('%d/%m/%Y'), '', g.proveedor, g.categoria,
                         f'{g.base_imponible:.2f}', f'{g.iva_deducible}%', '', f'{total:.2f}'])
    return response


def exportar_excel_gastos(request):
    """Vista específica para exportar gastos a Excel."""
    from django.utils import timezone
    campos = [
        ('Proveedor', 'proveedor'),
        ('Fecha', 'fecha'),
        ('Base Imponible', 'base_imponible'),
        ('IVA Deducible', 'iva_deducible'),
        ('Categoría', 'categoria'),
        ('Total Gasto', 'total_gasto'),
    ]
    return exportar_excel(request, 'gastos', 'lista_gastos', 'gastos', 'gastos', campos)


@login_required
@rol_requerido('AUTONOMO')
def exportar_excel_facturas(request):
    """Vista específica para exportar facturas a Excel."""
    from django.db.models import Q
    from .models import Factura
    campos = [
        ('Serie', 'serie'),
        ('Número', 'numero'),
        ('Cliente', 'cliente__nombre'),
        ('Fecha Expedición', 'fecha_expedicion'),
        ('Estado', 'estado'),
        ('Total', 'total'),
    ]
    return exportar_excel(request, 'facturas', 'lista_facturas', 'facturas', 'facturas', campos)


@login_required
@rol_requerido('AUTONOMO')
def crear_gasto(request):
    if request.method == 'POST':
        form = GastoForm(request.POST, request.FILES)
        if form.is_valid():
            gasto = form.save(commit=False)
            gasto.creado_por = request.user
            gasto.save()
            messages.success(request, 'Gasto creado correctamente.')
            return redirect('facturacion:lista_gastos')
    else:
        form = GastoForm()
    return render(request, 'facturacion/form_gasto.html', {'form': form, 'accion': 'Crear'})


@login_required
def editar_gasto(request, pk):
    gasto = get_object_or_404(Gasto, pk=pk)
    if request.method == 'POST':
        form = GastoForm(request.POST, request.FILES, instance=gasto)
        if form.is_valid():
            form.save()
            messages.success(request, 'Gasto actualizado correctamente.')
            return redirect('facturacion:lista_gastos')
    else:
        form = GastoForm(instance=gasto)
    return render(request, 'facturacion/form_gasto.html', {'form': form, 'accion': 'Editar', 'gasto': gasto})


@login_required
@rol_requerido('AUTONOMO')
def eliminar_gasto(request, pk):
    gasto = get_object_or_404(Gasto, pk=pk, borrado=False)
    if request.method == 'POST':
        gasto.borrado = True
        gasto.borrado_en = timezone.now()
        gasto.save(update_fields=['borrado', 'borrado_en'])
        messages.success(request, 'Gasto movido a la papelera.')
        return redirect('facturacion:lista_gastos')
    return render(request, 'facturacion/confirmar_eliminar.html', {'objeto': gasto, 'tipo': 'gasto'})


# ============================================================
# OCR PARA ESCANEAR TICKETS
# ============================================================

def ocr_procesar_ticket(imagen):
    """
    Procesa una imagen de ticket usando EasyOCR.
    Devuelve diccionario con campos extraídos: proveedor, fecha, base, ivA
    """
    # NOTE: EasyOCR requiere primera ejecución descargar modelos (~100MB)
    # Se instala con: pip install easyocr
    try:
        from easyocr import Reader
        # Inicializar lector una vez (cacheado en variable global en producción)
        reader = Reader(['es', 'en'], gpu=False)

        resultado = reader.readtext(imagen.read(), detail=0)
        texto_completo = " ".join(resultado)

        # Extraer datos con expresiones regulares simples
        import re

        # Buscar proveedor (palabras al inicio que parezcan nombres de empresas)
        proveedor = ""
        lineas = texto_completo.split('\n')
        for linea in lineas:
            linea = linea.strip()
            if len(linea) > 3 and len(linea) < 50:
                # Si la línea tiene mayúsculas y no es solo números, podría ser proveedor
                if any(c.isalpha() for c in linea) and not linea.isdigit():
                    proveedor = linea
                    break

        # Buscar fecha (patrón dd/mm/yyyy o dd-mm-yyyy)
        fecha = ""
        patron_fecha = r'(\d{1,2}[/\-]\d{1,2}[/\-]\d{4})'
        match = re.search(patron_fecha, texto_completo)
        if match:
            fecha = match.group(1)

        # Buscar cantidades/montos (números con 2 decimales o euros)
        base_imponible = 0
        importes = re.findall(r'€?\s?(\d{1,3}(?:\.\d{3})*?(?:,\d{2})?|\d+(?:,\d{2})?)', texto_completo)
        if importes:
            # Tomar el último importe grande (suele ser el total)
            for imp in reversed(importes):
                try:
                    base_imponible = float(imp.replace('.').replace(',', '.'))
                    if base_imponible > 10:  # Filtrar montos muy pequeños
                        break
                except:
                    continue

        return {
            'proveedor': proveedor or 'Ticket escaneado',
            'fecha': fecha or timezone.now().strftime('%d/%m/%Y'),
            'base_imponible': round(base_imponible, 2),
            'texto_completo': texto_completo[:500]  # Primeros 500 chars
        }

    except ImportError:
        # EasyOCR no instalado - return defaults
        return {
            'proveedor': 'Ticket (OCR no disponible)',
            'fecha': timezone.now().strftime('%d/%m/%Y'),
            'base_imponible': 0,
            'texto_completo': ''
        }
    except Exception as e:
        # Error en OCR - return defaults gracefully
        return {
            'proveedor': f'Ticket (error OCR: {str(e)[:30]})',
            'fecha': timezone.now().strftime('%d/%m/%Y'),
            'base_imponible': 0,
            'texto_completo': ''
        }


@login_required
def escanear_ticket(request):
    """
    Vista para escanear un ticket con la cámara o subir imagen.
    Usa EasyOCR para auto-llenar el formulario de gasto.
    """
    if request.method == 'POST':
        # Verificar que hay una imagen subida
        if 'imagen' in request.FILES:
            imagen = request.FILES['imagen']

            # Procesar con OCR
            datos_ocr = ocr_procesar_ticket(imagen)

            # Pre-llenar el formulario de gasto con los datos extraídos
            form = GastoForm(request.POST, request.FILES)
            if form.is_valid():
                gasto = form.save(commit=False)
                gasto.creado_por = request.user

                # Sobrescribir con los datos OCR si son válidos
                if datos_ocr['proveedor'] and datos_ocr['proveedor'] != 'Ticket (OCR no disponible)':
                    gasto.proveedor = datos_ocr['proveedor']
                if datos_ocr['fecha']:
                    gasto.fecha = datetime.strptime(datos_ocr['fecha'], '%d/%m/%Y').date()
                if datos_ocr['base_imponible'] > 0:
                    gasto.base_imponible = datos_ocr['base_imponible']

                gasto.save()
                messages.success(request, f'Ticket escaneado y guardado: {gasto.proveedor} - {gasto.base_imponible}€')
                return redirect('facturacion:lista_gastos')
        else:
            messages.error(request, 'Por favor sube una imagen del ticket')
    else:
        messages.error(request, 'Método no permitido')

    return render(request, 'facturacion/ocr_ticket.html', {
        'title': 'Escáner de Ticket OCR',
    })


# ============================================================
# GENERADOR DE INFORMES TRIMESTRALES
# ============================================================

@login_required
def informe_trimestral(request):
    """
    Genera el informe fiscal trimestral SIAE/Autónomos.
    Calcula base imponible, IVA e IRPF por trimestre.
    Devuelve un PDF listo para presentar en Hacienda.
    """
    ano_actual = timezone.now().date().year
    usuario = request.user

    # Datos anuales totales
    base_facturas = Factura.objects.filter(
        cliente__creado_por=usuario,
        fecha_expedicion__year=ano_actual
    ).aggregate(Sum('base_imponible'))

    iva_facturas = Factura.objects.filter(
        cliente__creado_por=usuario,
        fecha_expedicion__year=ano_actual
    ).aggregate(Sum('iva_total'))

    irpf_facturas = Factura.objects.filter(
        cliente__creado_por=usuario,
        fecha_expedicion__year=ano_actual
    ).aggregate(Sum('irpf_total'))

    base_gastos = Gasto.objects.filter(
        creado_por=usuario,
        fecha__year=ano_actual
    ).aggregate(Sum('base_imponible'))

    iva_gastos = Gasto.objects.filter(
        creado_por=usuario,
        fecha__year=ano_actual
    ).aggregate(Sum('iva_deducible'))

    # Resumen por trimestres
    trimestres = []
    for trimestre in range(1, 5):
        mes_inicial = (trimestre - 1) * 3 + 1
        mes_final = mes_inicial + 2

        base_q = Factura.objects.filter(
            cliente__creado_por=usuario,
            fecha_expedicion__year=ano_actual,
            fecha_expedicion__month__range=(mes_inicial, mes_final)
        ).aggregate(Sum('base_imponible'))

        iva_q = Factura.objects.filter(
            cliente__creado_por=usuario,
            fecha_expedicion__year=ano_actual,
            fecha_expedicion__month__range=(mes_inicial, mes_final)
        ).aggregate(Sum('iva_total'))

        irpf_q = Factura.objects.filter(
            cliente__creado_por=usuario,
            fecha_expedicion__year=ano_actual,
            fecha_expedicion__month__range=(mes_inicial, mes_final)
        ).aggregate(Sum('irpf_total'))

        gasto_q = Gasto.objects.filter(
            creado_por=usuario,
            fecha__year=ano_actual,
            fecha__month__range=(mes_inicial, mes_final)
        ).aggregate(Sum('base_imponible'))

        ivo_gasto_q = Gasto.objects.filter(
            creado_por=usuario,
            fecha__year=ano_actual,
            fecha__month__range=(mes_inicial, mes_final)
        ).aggregate(Sum('iva_deducible'))

        # Base imponible neto = facturas - gastos (solo base, no IVA/IRPF aún)
        base_neta = Decimal('0.00')
        if base_q['base_imponible__sum']:
            base_neta += base_q['base_imponible__sum']
        if gasto_q['base_imponible__sum']:
            base_neta -= gasto_q['base_imponible__sum']

        iva_neto = Decimal('0.00')
        if iva_q['iva_total__sum']:
            iva_neto += iva_q['iva_total__sum']
        if ivo_gasto_q['iva_deducible__sum']:
            ivo_neto -= ivo_gasto_q['iva_deducible__sum']

        irpf_neto = Decimal('0.00')
        if irpf_q['irpf_total__sum']:
            irpf_neto += irpf_q['irpf_total__sum']

        total_tr = base_neta + iva_neto - irpf_neto

        trimestres.append({
            'numero': trimestre,
            'meses': f'{mes_inicial}-{mes_final}',
            'base_facturas': base_q['base_imponible__sum'] or 0,
            'iva_facturas': iva_q['iva_total__sum'] or 0,
            'irpf_facturas': irpf_q['irpf_total__sum'] or 0,
            'base_gastos': gasto_q['base_imponible__sum'] or 0,
            'iva_gastos': ivo_gasto_q['iva_deducible__sum'] or 0,
            'base_neta': round(float(base_neta), 2),
            'iva_neto': round(float(iva_neto), 2),
            'irpf_neto': round(float(irpf_neto), 2),
            'total': round(float(total_tr), 2),
        })

    # Calcular totales anuales
    base_anual = base_facturas['base_imponible__sum'] or 0
    iva_anual = iva_facturas['iva_total__sum'] or 0
    irpf_anual = irpf_facturas['irpf_total__sum'] or 0
    base_gastos_anual = base_gastos['base_imponible__sum'] or 0
    iva_gastos_anual = iva_gastos['iva_deducible__sum'] or 0

    base_neta_anual = base_anual - base_gastos_anual
    iva_neta_anual = iva_anual - iva_gastos_anual
    irpf_neta_anual = irpf_anual
    total_anual = base_neta_anual + iva_neta_anual - irpf_neta_anual

    contexto = {
        'usuario': usuario,
        'ano': ano_actual,
        'trimestres': trimestres,
        'base_anual': round(float(base_neta_anual), 2),
        'iva_anual': round(float(iva_neta_anual), 2),
        'irpf_anual': round(float(irpf_neta_anual), 2),
        'total_anual': round(float(total_anual), 2),
    }

    # Intentar generar PDF, si falla mostrar HTML
    try:
        buffer = io.BytesIO()
        c = canvas.Canvas(buffer, pagesize=A4)
        ancho, alto = A4

        # Título
        c.setFont('Helvetica-Bold', 18)
        c.drawString(20 * mm, alto - 20 * mm, 'INFORME FISCAL TRIMESTRAL')
        c.setFont('Helvetica', 12)
        c.drawString(20 * mm, alto - 40 * mm, f'Año: {ano_actual} | Usuario: {usuario.get_full_name() or usuario.username}')
        c.drawString(20 * mm, alto - 50 * mm, f'Sede Electrónica de Hacienda - Modelo 303 / 131')

        # Tabla de trimestres
        y = alto - 80 * mm
        c.setFont('Helvetica-Bold', 9)
        headers = ['Trim.', 'Meses', 'Base Fact.', 'IVA Fact.', 'IRPF Fact.', 'Base G.', 'IVA G.', 'Total']
        x_positions = [20 * mm, 35 * mm, 75 * mm, 105 * mm, 130 * mm, 155 * mm, 175 * mm, 190 * mm]
        for i, h in enumerate(headers):
            c.drawString(x_positions[i], y, h)
        y -= 7 * mm

        c.setFont('Helvetica', 8)
        for t in trimestres:
            vals = [
                f"T{t['numero']}",
                t['meses'],
                f"{t['base_facturas']:.2f}",
                f"{t['iva_facturas']:.2f}",
                f"{t['irpf_facturas']:.2f}",
                f"{t['base_gastos']:.2f}",
                f"{t['iva_gastos']:.2f}",
                f"{t['total']:.2f}",
            ]
            for i, v in enumerate(vals):
                c.drawString(x_positions[i], y, v)
            y -= 5 * mm
            if y < 20 * mm:
                c.showPage()
                y = alto - 20 * mm

        # Totales anuales
        y -= 10 * mm
        c.setFont('Helvetica-Bold', 10)
        c.drawString(20 * mm, y, 'TOTAL ANUAL:')
        c.drawRightString(190 * mm, y, f"{float(base_neta_anual):.2f} €")
        y -= 6 * mm
        c.drawString(20 * mm, y, 'IVA Neto:')
        c.drawRightString(190 * mm, y, f"{float(iva_neta_anual):.2f} €")
        y -= 6 * mm
        c.drawString(20 * mm, y, 'IRPF Retenido:')
        c.drawRightString(190 * mm, y, f"{float(irpf_neta_anual):.2f} €")
        y -= 6 * mm
        c.drawString(20 * mm, y, 'TOTAL A PAGAR:')
        c.drawRightString(190 * mm, y, f"{float(total_anual):.2f} € ⬅️")

        c.setFont('Helvetica', 7)
        c.drawRightString(
            190 * mm, 15 * mm,
            f'Generado el {timezone.localtime().strftime("%d/%m/%Y %H:%M")}'
        )

        c.showPage()
        c.save()

        buffer.seek(0)
        response = HttpResponse(buffer, content_type='application/pdf')
        sello = timezone.localtime().strftime('%Y%m%d_%H%M%S')
        response['Content-Disposition'] = f'attachment; filename="informe_trimestral_{ano_actual}_{sello}.pdf"'
        return response

    except Exception as e:
        # Si hay error generando PDF, mostrar HTML de respaldo
        messages.warning(request, f'PDF generado con formato simplificado: {str(e)[:50]}')
        return render(request, 'facturacion/informe_trimestral.html', contexto)

# ============================================================
# HERRAMIENTAS FISCALES AVANZADAS
# ============================================================

def _trimestre_de(fecha):
    return (fecha.month - 1) // 3 + 1


def _rango_trimestre(anio, trimestre):
    mes_inicio = (trimestre - 1) * 3 + 1
    inicio = date(anio, mes_inicio, 1)
    if mes_inicio + 3 > 12:
        fin = date(anio, 12, 31)
    else:
        fin = date(anio, mes_inicio + 3, 1) - timedelta(days=1)
    return inicio, fin


@login_required
@rol_requerido('AUTONOMO')
def estimador_fiscal(request):
    """Estimador en vivo de IVA, IRPF (modelo 130) y cuota del trimestre."""
    hoy = timezone.now().date()
    anio = int(request.GET.get('anio', hoy.year))
    trimestre = int(request.GET.get('trimestre', _trimestre_de(hoy)))
    inicio, fin = _rango_trimestre(anio, trimestre)
    user = request.user

    facturas = Factura.objects.filter(
        creado_por=user, fecha_expedicion__range=(inicio, fin)
    ).exclude(estado='BORRADOR')
    gastos = Gasto.objects.filter(creado_por=user, fecha__range=(inicio, fin))

    iva_repercutido = facturas.aggregate(s=Sum('iva_total'))['s'] or Decimal('0')
    irpf_retenido = facturas.aggregate(s=Sum('irpf_total'))['s'] or Decimal('0')
    base_facturas = facturas.aggregate(s=Sum('base_imponible'))['s'] or Decimal('0')
    iva_soportado = gastos.aggregate(s=Sum('iva_deducible'))['s'] or Decimal('0')
    base_gastos = gastos.aggregate(s=Sum('base_imponible'))['s'] or Decimal('0')

    iva_a_pagar = iva_repercutido - iva_soportado
    base_neta = base_facturas - base_gastos
    # Modelo 130: 20% del beneficio menos las retenciones practicadas
    pago_fraccionado = (base_neta * Decimal('0.20')) - irpf_retenido

    # Cuota de autónomo del mes (se recuerda en la sesión)
    if 'cuota' in request.GET:
        request.session['cuota_autonomo'] = request.GET['cuota']
    cuota_autonomo = Decimal(request.session.get('cuota_autonomo', '0') or '0')

    total_pagar = iva_a_pagar + max(pago_fraccionado, Decimal('0')) + cuota_autonomo

    return render(request, 'facturacion/estimador_fiscal.html', {
        'anio': anio,
        'trimestre': trimestre,
        'inicio': inicio,
        'fin': fin,
        'iva_repercutido': iva_repercutido,
        'iva_soportado': iva_soportado,
        'iva_a_pagar': iva_a_pagar,
        'irpf_retenido': irpf_retenido,
        'base_facturas': base_facturas,
        'base_gastos': base_gastos,
        'base_neta': base_neta,
        'pago_fraccionado': pago_fraccionado,
        'cuota_autonomo': cuota_autonomo,
        'total_pagar': total_pagar,
        'num_facturas': facturas.count(),
        'num_gastos': gastos.count(),
    })


@login_required
@rol_requerido('AUTONOMO')
def cashflow(request):
    """Previsión de tesorería a 90 días: cobros previstos, gastos y alquileres."""
    from alquileres.models import Contrato

    hoy = timezone.now().date()
    horizonte = int(request.GET.get('dias', 90))
    fin = hoy + timedelta(days=horizonte)
    user = request.user

    eventos = []  # (fecha, concepto, importe con signo)

    # Cobros previstos: facturas pendientes (emitidas) a 30 días de su emisión
    pendientes = Factura.objects.filter(
        creado_por=user, estado='EMITIDA'
    ).select_related('cliente')
    for f in pendientes:
        vencimiento = f.fecha_expedicion + timedelta(days=30)
        if vencimiento < hoy:
            vencimiento = hoy  # vencidas: se esperan ya
        if vencimiento <= fin:
            eventos.append((vencimiento, f'Cobro factura {f.numero_completo} ({f.cliente.nombre})', f.total))

    # Gastos recurrentes: media mensual de los últimos 3 meses, al día 1
    hace_3_meses = hoy - timedelta(days=90)
    media_gastos = Gasto.objects.filter(
        creado_por=user, fecha__gte=hace_3_meses, fecha__lte=hoy
    ).aggregate(s=Sum('base_imponible'))['s'] or Decimal('0')
    media_gastos = media_gastos / 3

    # Alquileres: contratos activos del titular
    contratos = Contrato.objects.filter(titular=user, estado='ACTIVO')
    renta_mensual = sum((c.precio_contrato for c in contratos), Decimal('0'))

    # Repartir gastos y alquileres el día 1 de cada mes del horizonte
    cursor = hoy.replace(day=1)
    if cursor < hoy:
        mes = cursor.month + 1
        anio = cursor.year + (mes - 1) // 12
        cursor = date(anio, (mes - 1) % 12 + 1, 1)
    while cursor <= fin:
        if media_gastos:
            eventos.append((cursor, 'Gastos estimados del mes', -media_gastos))
        if renta_mensual:
            eventos.append((cursor, 'Renta de alquileres', renta_mensual))
        mes = cursor.month + 1
        anio = cursor.year + (mes - 1) // 12
        cursor = date(anio, (mes - 1) % 12 + 1, 1)

    eventos.sort(key=lambda e: e[0])

    # Serie diaria del saldo acumulado
    saldo = Decimal('0')
    serie = []
    diario = {}
    for fecha_e, _, importe in eventos:
        diario[fecha_e] = diario.get(fecha_e, Decimal('0')) + importe
    for i in range(horizonte + 1):
        dia = hoy + timedelta(days=i)
        saldo += diario.get(dia, Decimal('0'))
        serie.append({'dia': dia, 'saldo': saldo})

    # Puntos SVG normalizados (viewBox 0 0 900 240)
    valores = [float(p['saldo']) for p in serie]
    minimo = min(valores) if valores else 0
    maximo = max(valores) if valores else 0
    rango = (maximo - minimo) or 1
    ancho = 900
    alto = 240
    margen = 10
    puntos = []
    for i, valor in enumerate(valores):
        x = margen + (i / max(horizonte, 1)) * (ancho - 2 * margen)
        y = alto - margen - ((valor - minimo) / rango) * (alto - 2 * margen)
        puntos.append(f'{x:.1f},{y:.1f}')
    puntos_svg = ' '.join(puntos)
    area_svg = f'{margen},{alto - margen} ' + puntos_svg + f' {ancho - margen},{alto - margen}'

    cobros = sum((e[2] for e in eventos if e[2] > 0), Decimal('0'))
    pagos = sum((-e[2] for e in eventos if e[2] < 0), Decimal('0'))

    return render(request, 'facturacion/cashflow.html', {
        'hoy': hoy,
        'fin': fin,
        'horizonte': horizonte,
        'eventos': eventos[:60],
        'serie': serie,
        'puntos_svg': puntos_svg,
        'area_svg': area_svg,
        'saldo_final': serie[-1]['saldo'] if serie else Decimal('0'),
        'saldo_minimo': min(valores) if valores else 0,
        'cobros_previstos': cobros,
        'pagos_previstos': pagos,
        'minimo_y': minimo,
        'maximo_y': maximo,
    })


# ---------- Portal público del cliente ----------

def portal_cliente(request, token):
    """Página pública (sin login) donde el cliente ve sus facturas."""
    cliente = get_object_or_404(Cliente, portal_token=token)
    facturas = cliente.facturas.exclude(estado='BORRADOR').order_by('-fecha_expedicion')
    total = facturas.aggregate(s=Sum('total'))['s'] or Decimal('0')
    pendiente = facturas.filter(estado='EMITIDA').aggregate(s=Sum('total'))['s'] or Decimal('0')
    return render(request, 'facturacion/portal_cliente.html', {
        'cliente': cliente,
        'facturas': facturas,
        'total_facturado': total,
        'total_pendiente': pendiente,
    })


# ---------- Verificación pública de factura (QR) ----------

def verificar_factura(request, token):
    """Página pública que muestra los datos de una factura a partir de su token."""
    factura = get_object_or_404(Factura, token_verificacion=token)
    return render(request, 'facturacion/verificar_factura.html', {'factura': factura})


# ---------- Recordatorios de cobro ----------

@login_required
@rol_requerido('AUTONOMO')
def enviar_recordatorio(request, pk):
    """Envía por email un recordatorio de cobro al cliente de una factura."""
    factura = get_object_or_404(Factura, pk=pk)
    if request.method != 'POST':
        return redirect('facturacion:detalle_factura', pk=pk)

    if not factura.cliente.email:
        messages.error(request, f'El cliente {factura.cliente.nombre} no tiene email configurado.')
        return redirect('facturacion:detalle_factura', pk=pk)

    datos = factura.generar_contenido_email_cobro()
    try:
        send_mail(
            datos['asunto'],
            datos['contenido'],
            settings.DEFAULT_FROM_EMAIL,
            [factura.cliente.email],
            fail_silently=False,
        )
        factura.ultimo_recordatorio = timezone.now()
        factura.save(update_fields=['ultimo_recordatorio'])
        try:
            from usuarios.email_log import registrar_email
            registrar_email(tipo='RECORDATORIO', destinatarios=[factura.cliente.email], asunto=datos['asunto'], estado='OK', usuario=request.user)
        except Exception:
            pass
        messages.success(request, f'Recordatorio enviado a {factura.cliente.email}.')
    except Exception as error:
        try:
            from usuarios.email_log import registrar_email
            registrar_email(tipo='RECORDATORIO', destinatarios=[factura.cliente.email], asunto=datos.get('asunto','Recordatorio'), estado='ERROR', error=str(error), usuario=request.user)
        except Exception:
            pass
        messages.error(request, f'No se pudo enviar el recordatorio: {str(error)[:80]}')
    return redirect('facturacion:detalle_factura', pk=pk)


# ---------- Conciliación bancaria ----------

def _a_decimal(valor):
    """Convierte '1.234,56 €' o '1234.56' a Decimal."""
    texto = (valor or '').strip().replace('€', '').replace(' ', '')
    if not texto:
        return None
    if ',' in texto and '.' in texto:
        if texto.rfind(',') > texto.rfind('.'):
            texto = texto.replace('.', '').replace(',', '.')
        else:
            texto = texto.replace(',', '')
    elif ',' in texto:
        texto = texto.replace(',', '.')
    try:
        return Decimal(texto)
    except Exception:
        return None


def _parsear_fecha(valor):
    valor = (valor or '').strip()
    for formato in ('%d/%m/%Y', '%Y-%m-%d', '%d-%m-%Y', '%d/%m/%y'):
        try:
            return datetime.strptime(valor, formato).date()
        except ValueError:
            continue
    return None


@login_required
def conciliacion(request):
    """Sube un extracto CSV del banco y casa los ingresos con facturas."""
    from .forms import ExtractoBancoForm

    form = ExtractoBancoForm(request.POST or None, request.FILES or None)
    if request.method == 'POST' and form.is_valid():
        archivo = form.cleaned_data['archivo']
        nombre = (archivo.name or '').lower()
        filas = []
        try:
            if nombre.endswith('.xlsx'):
                from openpyxl import load_workbook
                wb = load_workbook(archivo, data_only=True)
                ws = wb.active
                for row in ws.iter_rows(values_only=True):
                    filas.append([("" if v is None else str(v)).strip() for v in row])
            else:
                contenido = archivo.read()
                texto = None
                for codificacion in ('utf-8-sig', 'latin-1'):
                    try:
                        texto = contenido.decode(codificacion)
                        break
                    except UnicodeDecodeError:
                        continue
                if texto is None:
                    messages.error(request, 'No se pudo leer el archivo. Usa CSV o Excel (.xlsx).')
                    filas = None
                else:
                    muestra = texto[:2000]
                    delimitador = ';' if muestra.count(';') > muestra.count(',') else ','
                    filas = list(csv.reader(io.StringIO(texto), delimiter=delimitador))
        except Exception as e:
            messages.error(request, f'No se pudo leer el archivo: {str(e)[:120]}')
            filas = None

        if filas is not None:
            importados = 0
            for fila in filas:
                if len(fila) < 2:
                    continue
                fecha_fila = None
                importe_fila = None
                concepto_fila = ''
                for celda in fila:
                    celda = '' if celda is None else str(celda).strip()
                    if not celda:
                        continue
                    if fecha_fila is None:
                        fecha_fila = _parsear_fecha(celda)
                        if fecha_fila is not None:
                            continue
                    posible = _a_decimal(celda)
                    if importe_fila is None and posible is not None:
                        importe_fila = posible
                        continue
                    # concepto: el texto más largo que no sea fecha/importe
                    if fecha_fila is not None and posible is None and len(celda) > len(concepto_fila):
                        concepto_fila = celda
                if fecha_fila and importe_fila is not None and concepto_fila:
                    MovimientoBanco.objects.create(
                        fecha=fecha_fila,
                        concepto=concepto_fila[:300],
                        importe=importe_fila,
                        creado_por=request.user,
                    )
                    importados += 1
            if importados == 0:
                messages.warning(request, 'No se han importado movimientos. Revisa que el archivo tenga fecha, concepto e importe.')
            else:
                messages.success(request, f'Movimientos importados: {importados}.')

    # Auto-conciliar: movimientos con importe positivo que casan con una factura
    sin_casar = MovimientoBanco.objects.filter(
        factura__isnull=True, importe__gt=0, creado_por=request.user
    )
    conciliados = 0
    for movimiento in sin_casar:
        candidata = Factura.objects.filter(
            creado_por=request.user, total=movimiento.importe
        ).exclude(estado='BORRADOR').first()
        if candidata:
            movimiento.factura = candidata
            movimiento.save(update_fields=['factura'])
            conciliados += 1

    qs = MovimientoBanco.objects.filter(creado_por=request.user).select_related('factura')
    q = (request.GET.get('q') or '').strip()
    estado = request.GET.get('estado', '')
    if q:
        condiciones = Q(concepto__icontains=q)
        try:
            from decimal import Decimal as D
            condiciones |= Q(importe=D(q.replace(',', '.')))
        except Exception:
            pass
        qs = qs.filter(condiciones)
    if estado == 'casado':
        qs = qs.filter(factura__isnull=False)
    elif estado == 'sin_casar':
        qs = qs.filter(factura__isnull=True)

    total_movimientos = MovimientoBanco.objects.filter(creado_por=request.user).count()
    paginator = Paginator(qs, 10)
    movimientos = paginator.get_page(request.GET.get('page'))

    return render(request, 'facturacion/conciliacion.html', {
        'form': form,
        'movimientos': movimientos,
        'conciliados': conciliados,
        'total_movimientos': total_movimientos,
        'q': q,
        'estado': estado,
        'filtrados': paginator.count,
    })


@login_required
def limpiar_movimientos(request):
    """Borra todos los movimientos bancarios importados del usuario."""
    if request.method == 'POST':
        borrados = MovimientoBanco.objects.filter(creado_por=request.user).delete()[0]
        messages.success(request, f'Movimientos eliminados: {borrados}.')
    return redirect('facturacion:conciliacion')


# ---------- Facturación recurrente ----------

def generar_facturas_recurrentes(usuario=None, hoy=None):
    """Genera las facturas de todas las plantillas recurrentes vencidas."""
    hoy = hoy or timezone.now().date()
    plantillas = FacturaRecurrente.objects.filter(activa=True, proxima_emision__lte=hoy)
    if usuario:
        plantillas = plantillas.filter(creado_por=usuario)
    generadas = []
    for plantilla in plantillas:
        factura = Factura(
            serie='REC',
            fecha_expedicion=hoy,
            fecha_operacion=hoy,
            cliente=plantilla.cliente,
            estado='EMITIDA',
            creado_por=plantilla.creado_por,
        )
        factura.save()
        linea = LineaFactura(
            factura=factura,
            descripcion=plantilla.concepto,
            cantidad=1,
            precio_unitario=plantilla.base,
            iva=plantilla.iva,
            irpf=plantilla.irpf,
        )
        linea.save()
        factura.base_imponible = linea.subtotal
        factura.iva_total = linea.iva_calculado
        factura.irpf_total = linea.irpf_calculado
        factura.total = linea.total_linea
        factura.hash_encadenado = ''  # recalcular con el total definitivo
        factura.save()

        plantilla.ultima_emision = plantilla.proxima_emision
        plantilla.proxima_emision = plantilla.siguiente_fecha()
        plantilla.save()
        generadas.append(factura)
    return generadas


@login_required
@rol_requerido('AUTONOMO')
def lista_recurrentes(request):
    qs = FacturaRecurrente.objects.filter(creado_por=request.user).select_related('cliente')
    q = (request.GET.get('q') or '').strip()
    periodicidad = request.GET.get('periodicidad', '')
    activa = request.GET.get('activa', '')
    if q:
        qs = qs.filter(Q(concepto__icontains=q) | Q(cliente__nombre__icontains=q))
    if periodicidad:
        qs = qs.filter(periodicidad=periodicidad)
    if activa == '1':
        qs = qs.filter(activa=True)
    elif activa == '0':
        qs = qs.filter(activa=False)
    qs = qs.order_by('-proxima_emision')
    paginator = Paginator(qs, 10)
    recurrentes = paginator.get_page(request.GET.get('page'))
    return render(request, 'facturacion/lista_recurrentes.html', {
        'recurrentes': recurrentes,
        'q': q,
        'periodicidad': periodicidad,
        'activa': activa,
        'periodicidades': FacturaRecurrente._meta.get_field('periodicidad').choices,
        'total': paginator.count,
    })

@login_required
def crear_recurrente(request):
    """Alta de una plantilla de facturación recurrente."""
    from .forms import FacturaRecurrenteForm

    if request.method == 'POST':
        form = FacturaRecurrenteForm(request.POST)
        if form.is_valid():
            plantilla = form.save(commit=False)
            plantilla.creado_por = request.user
            plantilla.save()
            messages.success(request, 'Plantilla recurrente creada.')
            return redirect('facturacion:lista_recurrentes')
    else:
        form = FacturaRecurrenteForm()
    return render(request, 'facturacion/form_recurrente.html', {'form': form, 'accion': 'Crear'})


@login_required
def toggle_recurrente(request, pk):
    """Activa o desactiva una plantilla recurrente."""
    plantilla = get_object_or_404(FacturaRecurrente, pk=pk, creado_por=request.user)
    plantilla.activa = not plantilla.activa
    plantilla.save(update_fields=['activa'])
    messages.success(request, f'Plantilla {"activada" if plantilla.activa else "desactivada"}.')
    return redirect('facturacion:lista_recurrentes')


@login_required
def generar_recurrentes_ahora(request):
    """Genera ahora las facturas recurrentes pendientes del usuario."""
    if request.method == 'POST':
        generadas = generar_facturas_recurrentes(usuario=request.user)
        messages.success(request, f'Facturas generadas: {len(generadas)}.')
        return redirect('facturacion:lista_facturas')
    return redirect('facturacion:lista_recurrentes')


# ---------- Libro registro de IVA ----------

def _datos_libro_iva(usuario, anio, trimestre):
    inicio, fin = _rango_trimestre(anio, trimestre)
    emitidas = Factura.objects.filter(
        creado_por=usuario, fecha_expedicion__range=(inicio, fin)
    ).exclude(estado='BORRADOR').select_related('cliente').order_by('fecha_expedicion', 'numero')
    recibidas = Gasto.objects.filter(
        creado_por=usuario, fecha__range=(inicio, fin)
    ).order_by('fecha')
    totales = {
        'base_emitidas': emitidas.aggregate(s=Sum('base_imponible'))['s'] or Decimal('0'),
        'iva_emitidas': emitidas.aggregate(s=Sum('iva_total'))['s'] or Decimal('0'),
        'base_recibidas': recibidas.aggregate(s=Sum('base_imponible'))['s'] or Decimal('0'),
        'iva_recibidas': recibidas.aggregate(s=Sum('iva_deducible'))['s'] or Decimal('0'),
    }
    totales['iva_neto'] = totales['iva_emitidas'] - totales['iva_recibidas']
    return inicio, fin, emitidas, recibidas, totales


@login_required
@rol_requerido('AUTONOMO')
def libro_iva(request):
    """Libro registro de IVA repercutido y soportado del trimestre."""
    hoy = timezone.now().date()
    anio = int(request.GET.get('anio', hoy.year))
    trimestre = int(request.GET.get('trimestre', _trimestre_de(hoy)))
    inicio, fin, emitidas, recibidas, totales = _datos_libro_iva(request.user, anio, trimestre)
    return render(request, 'facturacion/libro_iva.html', {
        'anio': anio,
        'trimestre': trimestre,
        'inicio': inicio,
        'fin': fin,
        'emitidas': emitidas,
        'recibidas': recibidas,
        'totales': totales,
    })


@login_required
def libro_iva_csv(request):
    """Exporta el libro de IVA del trimestre a CSV (listo para el gestor)."""
    hoy = timezone.now().date()
    anio = int(request.GET.get('anio', hoy.year))
    trimestre = int(request.GET.get('trimestre', _trimestre_de(hoy)))
    _, _, emitidas, recibidas, totales = _datos_libro_iva(request.user, anio, trimestre)

    response = HttpResponse(content_type='text/csv; charset=utf-8')
    sello = timezone.localtime().strftime('%Y%m%d_%H%M%S')
    response['Content-Disposition'] = f'attachment; filename="libro_iva_{anio}_T{trimestre}_{sello}.csv"'
    response.write('\ufeff')  # BOM para que Excel abra bien los acentos
    writer = csv.writer(response, delimiter=';')

    writer.writerow([f'LIBRO REGISTRO DE IVA - {anio} T{trimestre}'])
    writer.writerow([f'Generado: {timezone.localtime().strftime("%d/%m/%Y %H:%M")}'])
    writer.writerow([])
    writer.writerow(['IVA REPERCUTIDO (facturas emitidas)'])
    writer.writerow(['Fecha', 'Factura', 'Cliente', 'NIF', 'Base', 'IVA', 'Total'])
    for factura in emitidas:
        writer.writerow([
            factura.fecha_expedicion.strftime('%d/%m/%Y'),
            factura.numero_completo,
            factura.cliente.nombre,
            factura.cliente.nif_cif,
            f'{factura.base_imponible:.2f}'.replace('.', ','),
            f'{factura.iva_total:.2f}'.replace('.', ','),
            f'{factura.total:.2f}'.replace('.', ','),
        ])
    writer.writerow(['', '', '', 'TOTAL', f'{totales["base_emitidas"]:.2f}'.replace('.', ','), f'{totales["iva_emitidas"]:.2f}'.replace('.', ','), ''])
    writer.writerow([])
    writer.writerow(['IVA SOPORTADO (gastos deducibles)'])
    writer.writerow(['Fecha', 'Proveedor', 'Categoría', 'Base', 'IVA deducible'])
    for gasto in recibidas:
        writer.writerow([
            gasto.fecha.strftime('%d/%m/%Y'),
            gasto.proveedor,
            gasto.categoria,
            f'{gasto.base_imponible:.2f}'.replace('.', ','),
            f'{gasto.iva_deducible:.2f}'.replace('.', ','),
        ])
    writer.writerow(['', '', 'TOTAL', f'{totales["base_recibidas"]:.2f}'.replace('.', ','), f'{totales["iva_recibidas"]:.2f}'.replace('.', ',')])
    writer.writerow([])
    writer.writerow(['IVA NETO A INGRESAR', f'{totales["iva_neto"]:.2f}'.replace('.', ',')])
    return response


# ---------- Calendario fiscal ----------

@login_required
@rol_requerido('AUTONOMO')
def calendario_fiscal(request):
    hoy = timezone.now().date()
    q = (request.GET.get('q') or '').strip().lower()
    anio_filtro = request.GET.get('anio', '')

    eventos = []
    anios = (hoy.year - 1, hoy.year, hoy.year + 1)
    for anio in anios:
        for trimestre in range(1, 5):
            mes_limite = trimestre * 3 + 1
            if mes_limite > 12:
                fecha_limite = date(anio + 1, 1, 20)
            else:
                fecha_limite = date(anio, mes_limite, 20)
            eventos.append({'fecha': fecha_limite, 'titulo': f'IVA e IRPF del T{trimestre} de {anio}', 'modelo': '303 / 130', 'anio': anio})
            eventos.append({'fecha': fecha_limite, 'titulo': f'Retenciones del T{trimestre} de {anio}', 'modelo': '111 / 115', 'anio': anio})
        eventos.append({'fecha': date(anio, 1, 30), 'titulo': f'Resumen anual de retenciones ({anio - 1})', 'modelo': '190', 'anio': anio})
        eventos.append({'fecha': date(anio, 1, 30), 'titulo': f'Resumen anual de IVA ({anio - 1})', 'modelo': '390', 'anio': anio})

    eventos.sort(key=lambda e: e['fecha'])
    for evento in eventos:
        evento['dias'] = (evento['fecha'] - hoy).days
        if evento['dias'] < 0:
            evento['urgencia'] = 'secondary'
        elif evento['dias'] <= 10:
            evento['urgencia'] = 'danger'
        elif evento['dias'] <= 30:
            evento['urgencia'] = 'warning'
        else:
            evento['urgencia'] = 'success'

    proximos = [e for e in eventos if e['dias'] >= 0][:4]

    filtrados = [e for e in eventos if e['dias'] >= -30]
    if anio_filtro:
        try:
            filtrados = [e for e in filtrados if e['fecha'].year == int(anio_filtro)]
        except ValueError:
            pass
    if q:
        filtrados = [e for e in filtrados if q in e['titulo'].lower() or q in e['modelo'].lower() or q in e['fecha'].strftime('%d/%m/%Y')]

    paginator = Paginator(filtrados, 10)
    pagina = paginator.get_page(request.GET.get('page'))

    anios_disponibles = sorted({e['fecha'].year for e in eventos})
    return render(request, 'facturacion/calendario_fiscal.html', {
        'hoy': hoy,
        'eventos': pagina,
        'proximos': proximos,
        'q': request.GET.get('q', ''),
        'anio_filtro': anio_filtro,
        'anios_disponibles': anios_disponibles,
        'total': paginator.count,
    })

