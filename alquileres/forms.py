from django import forms

from .models import Inmueble, Contrato


class InmuebleForm(forms.ModelForm):
    class Meta:
        model = Inmueble
        fields = [
            'titulo', 'descripcion', 'tipo', 'direccion', 'codigo_postal',
            'poblacion', 'provincia', 'superficie', 'precio_mes', 'fecha_alta', 'activo',
        ]
        widgets = {
            'titulo': forms.TextInput(attrs={'class': 'form-control'}),
            'descripcion': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'tipo': forms.Select(attrs={'class': 'form-select'}),
            'direccion': forms.TextInput(attrs={'class': 'form-control'}),
            'codigo_postal': forms.TextInput(attrs={'class': 'form-control', 'maxlength': 5}),
            'poblacion': forms.TextInput(attrs={'class': 'form-control'}),
            'provincia': forms.TextInput(attrs={'class': 'form-control'}),
            'superficie': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': 0}),
            'precio_mes': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': 0}),
            'fecha_alta': forms.DateInput(format='%Y-%m-%d', attrs={'class': 'form-control', 'type': 'date'}),
            'activo': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


class ContratoForm(forms.ModelForm):
    class Meta:
        model = Contrato
        fields = ['inmueble', 'titular', 'fecha_inicio', 'fecha_fin', 'precio_contrato', 'deposito_garantia', 'estado']
        widgets = {
            'inmueble': forms.Select(attrs={'class': 'form-select'}),
            'titular': forms.Select(attrs={'class': 'form-select'}),
            'fecha_inicio': forms.DateInput(format='%Y-%m-%d', attrs={'class': 'form-control', 'type': 'date'}),
            'fecha_fin': forms.DateInput(format='%Y-%m-%d', attrs={'class': 'form-control', 'type': 'date'}),
            'precio_contrato': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': 0}),
            'deposito_garantia': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': 0}),
            'estado': forms.Select(attrs={'class': 'form-select'}),
        }
