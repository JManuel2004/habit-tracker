from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User

from .models import Habit


class HabitForm(forms.ModelForm):
    class Meta:
        model = Habit
        fields = ["name", "description", "kind", "icon", "color"]
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "Ej. Leer 20 minutos", "autofocus": True}),
            "description": forms.TextInput(attrs={"placeholder": "Opcional: por qué es importante para ti"}),
            "kind": forms.RadioSelect,
            "icon": forms.RadioSelect,
            "color": forms.RadioSelect,
        }

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        if not name:
            raise forms.ValidationError("Escribe un nombre para el hábito.")
        return name


class SignupForm(UserCreationForm):
    first_name = forms.CharField(label="Nombre", max_length=60, required=False,
                                 widget=forms.TextInput(attrs={"placeholder": "Cómo quieres que te saludemos"}))

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ["first_name", "username"]
        labels = {"username": "Usuario"}


class LoginForm(AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "Usuario"
        self.fields["username"].widget.attrs.update({"placeholder": "Tu usuario", "autofocus": True})
        self.fields["password"].widget.attrs.update({"placeholder": "Tu contraseña"})
