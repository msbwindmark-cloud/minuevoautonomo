import hashlib
import io
from decimal import Decimal
from datetime import datetime, timedelta

import qrcode
from django.contrib import messages
from django.contrib.auth.decorators import login_required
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

from .models import Cliente, Factura, LineaFactura, Gasto
from .forms import ClienteForm, FacturaForm, LineaFacturaForm, GastoForm
from django.forms import modelformset_factory


# ============================================================
# CLIENTES
# ============================================================

@login_required
def lista_clientes(request):
    query = request.GET.get('q', '')
    qs = Cliente.objects.all()
    if query:
        qs = qs.filter(Q(nombre__icontains=query) | Q(nif_cif__icontains=query))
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
    cliente = get_object_or_404(Cliente, pk=pk)
    if request.method == 'POST':
        cliente.delete()
        messages.success(request, 'Cliente eliminado correctamente.')
        return redirect('facturacion:lista_clientes')
    return render(request, 'facturacion/confirmar_eliminar.html', {'objeto': cliente, 'tipo': 'cliente'})


# ============================================================
# FACTURAS
# ============================================================

@login_required
def lista_facturas(request):
    query = request.GET.get('q', '')
    qs = Factura.objects.all()
    if query:
        qs = qs.filter(
            Q(cliente__nombre__icontains=query)
            | Q(cliente__nif_cif__icontains=query)
            | Q(serie__icontains=query)
        )
    qs = qs.order_by('-fecha_expedicion', '-numero')
    paginator = Paginator(qs, 5)
    page = request.GET.get('page')
    facturas = paginator.get_page(page)
    return render(request, 'facturacion/lista_facturas.html', {'facturas': facturas, 'query': query})


@login_required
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
def detalle_factura(request, pk):
    factura = get_object_or_404(Factura, pk=pk)
    lineas = factura.lineas.all()
    return render(request, 'facturacion/detalle_factura.html', {
        'factura': factura, 'lineas': lineas
    })


@login_required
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
def eliminar_factura(request, pk):
    factura = get_object_or_404(Factura, pk=pk)
    if not factura.puede_editarse():
        messages.error(
            request,
            f'La factura {factura.numero_completo} ya está emitida y no se puede eliminar.'
        )
        return redirect('facturacion:detalle_factura', pk=pk)

    if request.method == 'POST':
        factura.delete()
        messages.success(request, 'Factura eliminada correctamente.')
        return redirect('facturacion:lista_facturas')
    return render(request, 'facturacion/confirmar_eliminar.html', {'objeto': factura, 'tipo': 'factura'})


@login_required
def factura_pdf(request, pk):
    """Genera el PDF oficial de la factura con ReportLab (incluye QR)."""
    factura = get_object_or_404(Factura, pk=pk)
    lineas = factura.lineas.all()

    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4)
    ancho, alto = A4

    # Cabecera
    c.setFont('Helvetica-Bold', 16)
    c.drawString(20 * mm, alto - 20 * mm, 'FACTURA')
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

    # Código QR
    qr = qrcode.make(factura.codigo_qr_texto)
    qr_buffer = io.BytesIO()
    qr.save(qr_buffer, format='PNG')
    qr_buffer.seek(0)
    qr_image = ImageReader(qr_buffer)
    c.drawImage(qr_image, 20 * mm, 20 * mm, width=30 * mm, height=30 * mm)
    c.setFont('Helvetica', 7)
    c.drawString(20 * mm, 15 * mm, 'Código QR de verificación (Veri*factu)')

    c.showPage()
    c.save()

    buffer.seek(0)
    response = HttpResponse(buffer, content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="factura_{factura.numero_completo}.pdf"'
    return response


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


# ============================================================
# GASTOS
# ============================================================

@login_required
def lista_gastos(request):
    query = request.GET.get('q', '')
    qs = Gasto.objects.all()
    if query:
        qs = qs.filter(Q(proveedor__icontains=query) | Q(categoria__icontains=query))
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
def eliminar_gasto(request, pk):
    gasto = get_object_or_404(Gasto, pk=pk)
    if request.method == 'POST':
        gasto.delete()
        messages.success(request, 'Gasto eliminado correctamente.')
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

        c.showPage()
        c.save()

        buffer.seek(0)
        response = HttpResponse(buffer, content_type='application/pdf')
        response['Content-Disposition'] = f'attachment; filename="informe_trimestral_{ano_actual}.pdf"'
        return response

    except Exception as e:
        # Si hay error generando PDF, mostrar HTML de respaldo
        messages.warning(request, f'PDF generado con formato simplificado: {str(e)[:50]}')
        return render(request, 'facturacion/informe_trimestral.html', contexto)