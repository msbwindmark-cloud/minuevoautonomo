from django import forms
from django.contrib.auth.forms import UserCreationForm
from .models import Usuario, SolicitudAlta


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
            'activo_fiscal', 'objetivo_mensual', 'doble_factor_activo',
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
            'objetivo_mensual': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0'}),
            'doble_factor_activo': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


class SolicitudAltaForm(forms.ModelForm):
    """Formulario público para pedir una cuenta en la aplicación."""

    class Meta:
        model = SolicitudAlta
        fields = ['nombre', 'apellidos', 'email', 'telefono', 'mensaje']
        widgets = {
            'nombre': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Tu nombre'}),
            'apellidos': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Tus apellidos'}),
            'email': forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'tu@email.com'}),
            'telefono': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Opcional'}),
            'mensaje': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': '¿Para qué necesitas la cuenta? (opcional)'}),
        }

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if Usuario.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('Ya existe una cuenta con ese email. Usa «¿Ha olvidado su contraseña?» en el login.')
        if SolicitudAlta.objects.filter(email__iexact=email, estado='PENDIENTE').exists():
            raise forms.ValidationError('Ya hay una solicitud pendiente con ese email. Te avisaremos cuando se revise.')
        return email