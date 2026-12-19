from django import forms
from django.contrib.auth.forms import UserCreationForm
from .models import Usuario


class CustomUserCreationForm(UserCreationForm):
    """Formulario de creación de usuario personalizado."""

    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={'class': 'form-control'}),
        label='Email'
    )

    class Meta:
        model = Usuario
        fields = ('username', 'email', 'first_name', 'last_name')
        widgets = {
            'username': forms.TextInput(attrs={'class': 'form-control'}),
            'first_name': forms.TextInput(attrs={'class': 'form-control'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control'}),
        }

    def clean_email(self):
        email = self.cleaned_data['email']
        # Verificar que el email no esté ya registrado
        if Usuario.objects.filter(email=email).exists():
            raise forms.ValidationError('Este email ya está registrado.')
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        # Campos adicionales del modelo Usuario
        user.email = self.cleaned_data['email']
        if commit:
            user.save()
        return user


class UserEditForm(forms.ModelForm):
    """Formulario de edición de usuario."""

    class Meta:
        model = Usuario
        fields = (
            'tipo_usuario', 'numero_colegiado', 'direccion_fiscal',
            'codigo_postal', 'poblacion', 'provincia', 'pais',
            'activo_fiscal',
        )
        widgets = {
            'tipo_usuario': forms.Select(attrs={'class': 'form-select'}),
            'numero_colegiado': forms.TextInput(attrs={'class': 'form-control', 'maxlength': 20}),
            'direccion_fiscal': forms.TextInput(attrs={'class': 'form-control'}),
            'codigo_postal': forms.TextInput(attrs={'class': 'form-control', 'maxlength': 5}),
            'poblacion': forms.TextInput(attrs={'class': 'form-control'}),
            'provincia': forms.TextInput(attrs={'class': 'form-control'}),
            'pais': forms.TextInput(attrs={'class': 'form-control'}),
            'activo_fiscal': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }