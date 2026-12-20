from django import forms
from .models import Cliente, Factura, LineaFactura, Gasto, FacturaRecurrente


class ClienteForm(forms.ModelForm):
    class Meta:
        model = Cliente
        fields = ['nombre', 'nif_cif', 'email', 'direccion', 'tipo']
        widgets = {
            'nombre': forms.TextInput(attrs={'class': 'form-control'}),
            'nif_cif': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'direccion': forms.TextInput(attrs={'class': 'form-control'}),
            'tipo': forms.Select(attrs={'class': 'form-select'}),
        }


class FacturaForm(forms.ModelForm):
    class Meta:
        model = Factura
        # El número se asigna solo (correlativo por serie y año) en Factura.save()
        fields = ['cliente', 'estado', 'serie', 'fecha_expedicion', 'fecha_operacion']
        widgets = {
            'cliente': forms.Select(attrs={'class': 'form-select'}),
            'estado': forms.Select(attrs={'class': 'form-select'}),
            'serie': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'FAC'}),
            'fecha_expedicion': forms.DateInput(format='%Y-%m-%d', attrs={'class': 'form-control', 'type': 'date'}),
            'fecha_operacion': forms.DateInput(format='%Y-%m-%d', attrs={'class': 'form-control', 'type': 'date'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Serie por defecto al crear
        if not (self.instance and self.instance.pk):
            self.fields['serie'].initial = 'FAC'
        # Si la factura ya está emitida, bloquear edición de campos críticos
        if self.instance and self.instance.pk and not self.instance.puede_editarse():
            for field in self.fields:
                self.fields[field].disabled = True


class LineaFacturaForm(forms.ModelForm):
    class Meta:
        model = LineaFactura
        fields = ['descripcion', 'cantidad', 'precio_unitario', 'iva', 'irpf']
        widgets = {
            'descripcion': forms.TextInput(attrs={'class': 'form-control linea-descripcion'}),
            'cantidad': forms.NumberInput(attrs={'class': 'form-control linea-cantidad', 'step': '0.01', 'min': '0'}),
            'precio_unitario': forms.NumberInput(attrs={'class': 'form-control linea-precio', 'step': '0.01', 'min': '0'}),
            'iva': forms.Select(attrs={'class': 'form-select linea-iva'}),
            'irpf': forms.NumberInput(attrs={'class': 'form-control linea-irpf', 'step': '0.01', 'min': '0'}),
        }


class GastoForm(forms.ModelForm):
    class Meta:
        model = Gasto
        fields = ['proveedor', 'fecha', 'base_imponible', 'iva_deducible', 'categoria', 'archivo_adjunto']
        widgets = {
            'proveedor': forms.TextInput(attrs={'class': 'form-control'}),
            'fecha': forms.DateInput(format='%Y-%m-%d', attrs={'class': 'form-control', 'type': 'date'}),
            'base_imponible': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0'}),
            'iva_deducible': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0'}),
            'categoria': forms.TextInput(attrs={'class': 'form-control'}),
            'archivo_adjunto': forms.ClearableFileInput(attrs={'class': 'form-control'}),
        }

class FacturaRecurrenteForm(forms.ModelForm):
    class Meta:
        model = FacturaRecurrente
        fields = ['cliente', 'concepto', 'base', 'iva', 'irpf', 'periodicidad', 'proxima_emision', 'activa']
        widgets = {
            'cliente': forms.Select(attrs={'class': 'form-select'}),
            'concepto': forms.TextInput(attrs={'class': 'form-control'}),
            'base': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0'}),
            'iva': forms.Select(attrs={'class': 'form-select'}),
            'irpf': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0'}),
            'periodicidad': forms.Select(attrs={'class': 'form-select'}),
            'proxima_emision': forms.DateInput(format='%Y-%m-%d', attrs={'class': 'form-control', 'type': 'date'}),
            'activa': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


class ExtractoBancoForm(forms.Form):
    archivo = forms.FileField(
        label='Extracto bancario (CSV o Excel)',
        widget=forms.ClearableFileInput(attrs={'class': 'form-control', 'accept': '.csv,.xlsx'}),
        help_text='Archivo CSV o Excel (.xlsx) con columnas: fecha, concepto, importe',
    )
