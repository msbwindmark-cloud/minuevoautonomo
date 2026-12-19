from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import render, get_object_or_404, redirect
from django.utils import timezone

from .models import Inmueble, Contrato


# ============================================================
# INMUEBLES
# ============================================================

@login_required
def lista_inmuebles(request):
    query = request.GET.get('q', '')
    qs = Inmueble.objects.all()
    if query:
        qs = qs.filter(
            Q(titulo__icontains=query) |
            Q(direccion__icontains=query) |
            Q(poblacion__icontains=query)
        )
    qs = qs.order_by('-fecha_alta')
    paginator = Paginator(qs, 5)
    page = request.GET.get('page')
    inmuebles = paginator.get_page(page)
    return render(request, 'alquileres/lista_inmuebles.html', {
        'inmuebles': inmuebles, 'query': query
    })


@login_required
def crear_inmueble(request):
    if request.method == 'POST':
        # Procesar formulario simple
        titulo = request.POST.get('titulo')
        descripcion = request.POST.get('descripcion')
        tipo = request.POST.get('tipo')
        direccion = request.POST.get('direccion')
        codigo_postal = request.POST.get('codigo_postal')
        poblacion = request.POST.get('poblacion')
        provincia = request.POST.get('provincia')
        superficie = request.POST.get('superficie')
        precio_mes = request.POST.get('precio_mes')

        inmueble = Inmueble.objects.create(
            titulo=titulo, descripcion=descripcion, tipo=tipo,
            direccion=direccion, codigo_postal=codigo_postal,
            poblacion=poblacion, provincia=provincia,
            superficie=superficie, precio_mes=precio_mes,
        )
        messages.success(request, f'Inmueble {inmueble.titulo} creado correctamente.')
        return redirect('alquileres:lista_inmuebles')
    return render(request, 'alquileres/form_inmueble.html', {'accion': 'Crear'})


@login_required
def detalle_inmueble(request, pk):
    inmueble = get_object_or_404(Inmueble, pk=pk)
    return render(request, 'alquileres/detalle_inmueble.html', {'inmueble': inmueble})


# ============================================================
# CONTRATOS
# ============================================================

@login_required
def lista_contratos(request):
    query = request.GET.get('q', '')
    qs = Contrato.objects.all()
    if query:
        qs = qs.filter(
            Q(inmueble__titulo__icontains=query) |
            Q(titular__nombre__icontains=query)
        )
    qs = qs.order_by('-fecha_inicio')
    paginator = Paginator(qs, 5)
    page = request.GET.get('page')
    contratos = paginator.get_page(page)
    return render(request, 'alquileres/lista_contratos.html', {
        'contratos': contratos, 'query': query
    })


@login_required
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
def detalle_contrato(request, pk):
    contrato = get_object_or_404(Contrato, pk=pk)
    return render(request, 'alquileres/detalle_contrato.html', {'contrato': contrato})