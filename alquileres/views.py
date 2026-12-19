from django.contrib import messages
from django.contrib.auth.decorators import login_required
from usuarios.decorators import rol_requerido
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import render, get_object_or_404, redirect
from django.utils import timezone

from .models import Inmueble, Contrato
from .forms import InmuebleForm
from usuarios.models import Usuario


# ============================================================
# INMUEBLES
# ============================================================

@login_required
@rol_requerido('PROPIETARIO')
def lista_inmuebles(request):
    query = request.GET.get('q', '').strip()
    qs = Inmueble.objects.all()
    if query:
        condiciones = (
            Q(titulo__icontains=query)
            | Q(direccion__icontains=query)
            | Q(poblacion__icontains=query)
            | Q(provincia__icontains=query)
            | Q(codigo_postal__icontains=query)
            | Q(descripcion__icontains=query)
            | Q(tipo__icontains=query)
        )
        try:
            from decimal import Decimal, InvalidOperation
            precio = Decimal(query.replace(',', '.'))
            condiciones |= Q(precio_mes=precio)
        except (InvalidOperation, ValueError):
            pass
        qs = qs.filter(condiciones)
    qs = qs.order_by('-fecha_alta')
    paginator = Paginator(qs, 5)
    page = request.GET.get('page')
    inmuebles = paginator.get_page(page)
    return render(request, 'alquileres/lista_inmuebles.html', {
        'inmuebles': inmuebles, 'query': query
    })


@login_required
@rol_requerido('PROPIETARIO')
def crear_inmueble(request):
    if request.method == 'POST':
        form = InmuebleForm(request.POST)
        if form.is_valid():
            inmueble = form.save()
            messages.success(request, f'Inmueble {inmueble.titulo} creado correctamente.')
            return redirect('alquileres:lista_inmuebles')
    else:
        form = InmuebleForm()
    return render(request, 'alquileres/form_inmueble.html', {'form': form, 'accion': 'Crear'})


@login_required
def detalle_inmueble(request, pk):
    inmueble = get_object_or_404(Inmueble, pk=pk, borrado=False)
    return render(request, 'alquileres/detalle_inmueble.html', {'inmueble': inmueble})


@login_required
@rol_requerido('PROPIETARIO')
def editar_inmueble(request, pk):
    inmueble = get_object_or_404(Inmueble, pk=pk, borrado=False)
    if request.method == 'POST':
        form = InmuebleForm(request.POST, instance=inmueble)
        if form.is_valid():
            form.save()
            messages.success(request, f'Inmueble {inmueble.titulo} actualizado correctamente.')
            return redirect('alquileres:detalle_inmueble', pk=inmueble.pk)
    else:
        form = InmuebleForm(instance=inmueble)
    return render(request, 'alquileres/form_inmueble.html', {'form': form, 'accion': 'Editar'})


# ============================================================
# CONTRATOS
# ============================================================

@login_required
@rol_requerido('PROPIETARIO')
def lista_contratos(request):
    query = request.GET.get('q', '').strip()
    qs = Contrato.objects.select_related('inmueble', 'titular')
    if query:
        condiciones = (
            Q(inmueble__titulo__icontains=query)
            | Q(inmueble__direccion__icontains=query)
            | Q(inmueble__poblacion__icontains=query)
            | Q(titular__username__icontains=query)
            | Q(titular__first_name__icontains=query)
            | Q(titular__last_name__icontains=query)
            | Q(titular__email__icontains=query)
            | Q(estado__icontains=query)
        )
        # Fechas: dd/mm/aaaa o aaaa-mm-dd
        from datetime import datetime
        for formato in ('%d/%m/%Y', '%Y-%m-%d', '%d-%m-%Y'):
            try:
                fecha = datetime.strptime(query, formato).date()
            except ValueError:
                continue
            condiciones |= Q(fecha_inicio=fecha) | Q(fecha_fin=fecha)
            break
        qs = qs.filter(condiciones)
    qs = qs.order_by('-fecha_inicio')
    paginator = Paginator(qs, 5)
    page = request.GET.get('page')
    contratos = paginator.get_page(page)
    return render(request, 'alquileres/lista_contratos.html', {
        'contratos': contratos, 'query': query
    })


@login_required
@rol_requerido('PROPIETARIO')
def crear_contrato(request):
    if request.method == 'POST':
        titulo = request.POST.get('titulo_inmueble')
        fecha_inicio = request.POST.get('fecha_inicio')
        fecha_fin = request.POST.get('fecha_fin')
        precio_contrato = request.POST.get('precio_contrato')
        deposito_garantia = request.POST.get('deposito_garantia')
        titular_id = request.POST.get('titular')

        try:
            inmueble = Inmueble.objects.get(titulo=titulo)
        except Inmueble.DoesNotExist:
            inmueble = Inmueble.objects.create(titulo=titulo)

        contrato = Contrato.objects.create(
            inmueble=inmueble,
            titular_id=titular_id,
            fecha_inicio=fecha_inicio,
            fecha_fin=fecha_fin,
            precio_contrato=precio_contrato,
            deposito_garantia=deposito_garantia,
        )
        messages.success(request, f'Contrato creado correctamente.')
        return redirect('alquileres:lista_contratos')
    inmuebles = Inmueble.objects.filter(activo=True)
    usuarios = Usuario.objects.filter(tipo_usuario='AUTONOMO')
    return render(request, 'alquileres/form_contrato.html', {
        'accion': 'Crear', 'inmuebles': inmuebles, 'usuarios': usuarios
    })


@login_required
@rol_requerido('PROPIETARIO')
def detalle_contrato(request, pk):
    contrato = get_object_or_404(Contrato, pk=pk, borrado=False)
    return render(request, 'alquileres/detalle_contrato.html', {'contrato': contrato})


@login_required
@rol_requerido('PROPIETARIO')
def editar_contrato(request, pk):
    from .forms import ContratoForm

    contrato = get_object_or_404(Contrato, pk=pk, borrado=False)
    if request.method == 'POST':
        form = ContratoForm(request.POST, instance=contrato)
        if form.is_valid():
            form.save()
            messages.success(request, 'Contrato actualizado correctamente.')
            return redirect('alquileres:detalle_contrato', pk=contrato.pk)
    else:
        form = ContratoForm(instance=contrato)
    return render(request, 'alquileres/form_contrato.html', {'form': form, 'accion': 'Editar'})

@login_required
@rol_requerido('PROPIETARIO')
def eliminar_inmueble(request, pk):
    inmueble = get_object_or_404(Inmueble, pk=pk, borrado=False)
    if request.method == 'POST':
        inmueble.borrado = True
        inmueble.borrado_en = timezone.now()
        inmueble.save(update_fields=['borrado', 'borrado_en'])
        messages.success(request, 'Inmueble movido a la papelera.')
        return redirect('alquileres:lista_inmuebles')
    return render(request, 'facturacion/confirmar_eliminar.html', {'objeto': inmueble, 'tipo': 'inmueble'})

@login_required
@rol_requerido('PROPIETARIO')
def eliminar_contrato(request, pk):
    contrato = get_object_or_404(Contrato, pk=pk, borrado=False)
    if request.method == 'POST':
        contrato.borrado = True
        contrato.borrado_en = timezone.now()
        contrato.save(update_fields=['borrado', 'borrado_en'])
        messages.success(request, 'Contrato movido a la papelera.')
        return redirect('alquileres:lista_contratos')
    return render(request, 'facturacion/confirmar_eliminar.html', {'objeto': contrato, 'tipo': 'contrato'})
