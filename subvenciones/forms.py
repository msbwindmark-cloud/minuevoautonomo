from django import forms

from .models import Convocatoria


class ConvocatoriaForm(forms.ModelForm):
    class Meta:
        model = Convocatoria
        fields = [
            'titulo', 'descripcion', 'entidad_Convocante', 'class_convocatoria',
            'estado', 'fecha_publicacion', 'fecha_limite_solicitud',
            'importe_total', 'requisitos',
        ]
        widgets = {
            'titulo': forms.TextInput(attrs={'class': 'form-control'}),
            'descripcion': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'entidad_Convocante': forms.TextInput(attrs={'class': 'form-control'}),
            'class_convocatoria': forms.Select(attrs={'class': 'form-select'}),
            'estado': forms.Select(attrs={'class': 'form-select'}),
            'fecha_publicacion': forms.DateInput(format='%Y-%m-%d', attrs={'class': 'form-control', 'type': 'date'}),
            'fecha_limite_solicitud': forms.DateInput(format='%Y-%m-%d', attrs={'class': 'form-control', 'type': 'date'}),
            'importe_total': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': 0}),
            'requisitos': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
        }
