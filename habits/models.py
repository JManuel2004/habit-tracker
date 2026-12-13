from django.conf import settings
from django.db import models

COLOR_CHOICES = [
    ("esmeralda", "Esmeralda"),
    ("azul", "Azul"),
    ("indigo", "Índigo"),
    ("violeta", "Violeta"),
    ("rosa", "Rosa"),
    ("ambar", "Ámbar"),
    ("turquesa", "Turquesa"),
    ("pizarra", "Pizarra"),
]
COLOR_HEX = {
    "esmeralda": "#10b981",
    "azul": "#3b82f6",
    "indigo": "#6366f1",
    "violeta": "#8b5cf6",
    "rosa": "#ec4899",
    "ambar": "#f59e0b",
    "turquesa": "#14b8a6",
    "pizarra": "#64748b",
}
ICON_CHOICES = [
    (icon, icon)
    for icon in [
        "💪", "🏃", "📚", "💧", "🧘", "🍎", "😴", "📝", "🎯", "🦷", "💻", "🌱",
        "🚭", "🍺", "📱", "🍔", "🍬", "🎮", "☕", "🛒", "⏰", "🛋️",
    ]
]


class Habit(models.Model):
    GOOD = "good"
    BAD = "bad"
    KIND_CHOICES = [(GOOD, "Bueno"), (BAD, "Malo")]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="habits")
    name = models.CharField("nombre", max_length=80)
    description = models.CharField("descripción", max_length=240, blank=True)
    kind = models.CharField("tipo", max_length=4, choices=KIND_CHOICES, default=GOOD)
    color = models.CharField("color", max_length=12, choices=COLOR_CHOICES, default="esmeralda")
    icon = models.CharField("ícono", max_length=8, choices=ICON_CHOICES, default="🎯")
    archived = models.BooleanField("archivado", default=False)
    created_at = models.DateTimeField("creado", auto_now_add=True)
    updated_at = models.DateTimeField("actualizado", auto_now=True)

    class Meta:
        ordering = ["created_at", "id"]
        verbose_name = "hábito"
        verbose_name_plural = "hábitos"

    def __str__(self):
        return self.name

    @property
    def is_good(self):
        return self.kind == self.GOOD

    @property
    def color_hex(self):
        return COLOR_HEX.get(self.color, COLOR_HEX["esmeralda"])

    def success_of(self, done):
        """Un registro es un éxito si se hizo el hábito bueno o si NO se cayó en el malo."""
        return bool(done) if self.is_good else not done

    def done_for(self, success):
        """Valor de 'done' que representa un día exitoso (o fallido)."""
        return bool(success) if self.is_good else not success

    def label_for(self, state):
        labels = {
            "success": "Hecho" if self.is_good else "No caí",
            "fail": "No hecho" if self.is_good else "Caí",
        }
        return labels.get(state, "Sin registro")


class HabitLog(models.Model):
    """Registro diario. done=True significa: lo hice (bueno) / caí (malo)."""

    habit = models.ForeignKey(Habit, on_delete=models.CASCADE, related_name="logs")
    date = models.DateField("fecha")
    done = models.BooleanField("ocurrió")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date"]
        constraints = [models.UniqueConstraint(fields=["habit", "date"], name="unique_log_per_habit_day")]
        verbose_name = "registro"
        verbose_name_plural = "registros"

    def __str__(self):
        return f"{self.habit} · {self.date} · {self.done}"

    @property
    def success(self):
        return self.habit.success_of(self.done)
