from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User

from .models import ATTR_CHOICES, KIT_COLORS, Habit, Player

KIT_COLOR_VALUES = [c for c, _ in KIT_COLORS]


class HabitForm(forms.ModelForm):
    RULE_FIELDS = ("kind", "attr1", "attr2", "difficulty")

    class Meta:
        model = Habit
        fields = ["name", "description", "kind", "attr1", "attr2", "difficulty", "icon", "color"]
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "Ej. Entrenar 30 minutos", "autofocus": True, "maxlength": 80}),
            "description": forms.TextInput(attrs={"placeholder": "Opcional: por qué es importante para ti"}),
            "kind": forms.RadioSelect,
            "attr1": forms.RadioSelect,
            "attr2": forms.RadioSelect,
            "difficulty": forms.RadioSelect,
            "icon": forms.RadioSelect,
            "color": forms.RadioSelect,
        }

    def __init__(self, *args, locked=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.locked = locked
        self.fields["attr2"].required = False
        self.fields["attr2"].choices = [("", "Ninguno")] + list(ATTR_CHOICES)
        if locked:
            for name in self.RULE_FIELDS:
                self.fields[name].disabled = True

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        if not name:
            raise forms.ValidationError("Escribe un nombre para el hábito.")
        return name

    def clean(self):
        data = super().clean()
        if data.get("attr2") and data.get("attr2") == data.get("attr1"):
            data["attr2"] = ""
        return data


class PlayerForm(forms.ModelForm):
    kit_primary = forms.ChoiceField(label="Color principal", choices=KIT_COLORS, widget=forms.RadioSelect)
    kit_secondary = forms.ChoiceField(label="Color secundario", choices=KIT_COLORS, widget=forms.RadioSelect)

    class Meta:
        model = Player
        fields = ["name", "number", "position", "country", "foot", "kit_primary", "kit_secondary", "kit_style", "public_ranking"]
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "Ej. J. Cardona", "maxlength": 24, "autofocus": True, "data-preview": "name"}),
            "number": forms.NumberInput(attrs={"min": 1, "max": 99, "data-preview": "number"}),
            "position": forms.RadioSelect,
            "foot": forms.RadioSelect,
            "kit_style": forms.RadioSelect,
            "country": forms.Select(attrs={"data-preview": "country"}),
        }
        labels = {"public_ranking": "Quiero aparecer en el ranking público (por forma semanal)"}

    def clean_name(self):
        name = " ".join(self.cleaned_data["name"].split())
        if len(name) < 2:
            raise forms.ValidationError("El nombre debe tener al menos 2 caracteres.")
        return name

    def clean(self):
        data = super().clean()
        if data.get("kit_primary") and data.get("kit_primary") == data.get("kit_secondary"):
            self.add_error("kit_secondary", "Elige un color secundario distinto al principal para que se lea el dorsal.")
        return data

    def clean_number(self):
        n = self.cleaned_data["number"]
        if n is None or not 1 <= n <= 99:
            raise forms.ValidationError("El dorsal va del 1 al 99.")
        return n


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
