from django.conf import settings
from django.db import models
from django.utils import timezone

from .game import ATTR_LABELS, ATTRS, DIFFICULTY_WEIGHT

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


ATTR_CHOICES = [(a, ATTR_LABELS[a]) for a in ATTRS]
DIFFICULTY_CHOICES = [("facil", "Fácil"), ("media", "Media"), ("dificil", "Difícil")]
POSITION_CHOICES = [("POR", "Portero"), ("DEF", "Defensa"), ("MED", "Mediocampista"), ("DEL", "Delantero")]
FOOT_CHOICES = [("derecho", "Derecho"), ("izquierdo", "Izquierdo"), ("ambos", "Ambidiestro")]
KIT_STYLE_CHOICES = [("lisa", "Lisa"), ("rayas", "Rayas"), ("franja", "Franja diagonal"), ("mitades", "Mitades"), ("cuello", "Detalle en cuello")]
KIT_COLORS = [
    ("#0f172a", "Noche"), ("#ffffff", "Blanco"), ("#dc2626", "Rojo"), ("#2563eb", "Azul"),
    ("#16a34a", "Verde"), ("#facc15", "Amarillo"), ("#7c3aed", "Morado"), ("#f97316", "Naranja"),
    ("#0ea5e9", "Celeste"), ("#be185d", "Vino"), ("#64748b", "Gris"), ("#14b8a6", "Turquesa"),
]
COUNTRY_CHOICES = [
    ("", "Sin bandera"),
    ("CO", "Colombia"), ("AR", "Argentina"), ("BR", "Brasil"), ("CL", "Chile"), ("EC", "Ecuador"),
    ("PE", "Perú"), ("UY", "Uruguay"), ("PY", "Paraguay"), ("BO", "Bolivia"), ("VE", "Venezuela"),
    ("MX", "México"), ("US", "Estados Unidos"), ("CR", "Costa Rica"), ("PA", "Panamá"),
    ("ES", "España"), ("PT", "Portugal"), ("FR", "Francia"), ("IT", "Italia"), ("DE", "Alemania"),
    ("GB", "Reino Unido"), ("NL", "Países Bajos"), ("JP", "Japón"), ("MA", "Marruecos"), ("NG", "Nigeria"),
]
MAX_ACTIVE_HABITS = 12


def flag_emoji(code):
    if not code or len(code) != 2:
        return ""
    return "".join(chr(0x1F1E6 + ord(c) - ord("A")) for c in code.upper())


class Player(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="player")
    name = models.CharField("nombre del jugador", max_length=24)
    number = models.PositiveSmallIntegerField("dorsal", default=10)
    position = models.CharField("posición", max_length=3, choices=POSITION_CHOICES, default="MED")
    country = models.CharField("nacionalidad", max_length=2, choices=COUNTRY_CHOICES, blank=True)
    foot = models.CharField("pierna hábil", max_length=10, choices=FOOT_CHOICES, default="derecho")
    kit_primary = models.CharField("color principal", max_length=7, default="#2563eb")
    kit_secondary = models.CharField("color secundario", max_length=7, default="#ffffff")
    kit_style = models.CharField("diseño de camiseta", max_length=10, choices=KIT_STYLE_CHOICES, default="lisa")
    public_ranking = models.BooleanField("aparecer en el ranking", default=False)
    start_date = models.DateField("inicio de carrera", default=timezone.localdate)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "jugador"
        verbose_name_plural = "jugadores"

    def __str__(self):
        return f"{self.name} #{self.number}"

    @property
    def flag(self):
        return flag_emoji(self.country)

    @property
    def initials(self):
        parts = [p for p in self.name.split() if p]
        return ("".join(p[0] for p in parts[:2]) or "?").upper()


class Habit(models.Model):
    GOOD = "good"
    BAD = "bad"
    KIND_CHOICES = [(GOOD, "Bueno"), (BAD, "Malo")]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="habits")
    name = models.CharField("nombre", max_length=80)
    description = models.CharField("descripción", max_length=240, blank=True)
    kind = models.CharField("tipo", max_length=4, choices=KIND_CHOICES, default=GOOD)
    attr1 = models.CharField("atributo principal", max_length=12, choices=ATTR_CHOICES, default="mentalidad")
    attr2 = models.CharField("atributo secundario", max_length=12, choices=ATTR_CHOICES, blank=True, default="")
    difficulty = models.CharField("dificultad", max_length=8, choices=DIFFICULTY_CHOICES, default="media")
    color = models.CharField("color", max_length=12, choices=COLOR_CHOICES, default="esmeralda")
    icon = models.CharField("ícono", max_length=8, choices=ICON_CHOICES, default="🎯")
    archived = models.BooleanField("archivado", default=False)
    archived_at = models.DateTimeField("archivado el", null=True, blank=True)
    deleted_at = models.DateTimeField("eliminado el", null=True, blank=True)
    rules_confirmed = models.BooleanField("reglas fijadas", default=True)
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

    @property
    def created_date(self):
        return timezone.localtime(self.created_at).date() if self.created_at else timezone.localdate()

    @property
    def weight(self):
        return DIFFICULTY_WEIGHT.get(self.difficulty, 1.5)

    @property
    def attr_labels(self):
        return [ATTR_LABELS[a] for a in (self.attr1, self.attr2) if a]

    def is_active_on(self, day):
        """Archivar o eliminar surte efecto desde el día siguiente (no se puede esquivar el día en curso)."""
        if self.created_date > day:
            return False
        for stamp in (self.archived_at, self.deleted_at):
            if stamp and timezone.localtime(stamp).date() < day:
                return False
        if self.archived and not self.archived_at:
            return False
        return True

    def rules_locked(self, today=None):
        """Tipo, atributos y dificultad solo se pueden cambiar el mismo día de creación."""
        today = today or timezone.localdate()
        if not self.rules_confirmed:  # hábitos creados antes del modo jugador: una configuración inicial
            return False
        return self.created_date < today

    def success_of(self, done):
        return bool(done) if self.is_good else not done

    def done_for(self, success):
        return bool(success) if self.is_good else not success

    def label_for(self, state):
        labels = {
            "success": "Hecho" if self.is_good else "No caí",
            "fail": "No hecho" if self.is_good else "Caí",
        }
        return labels.get(state, "Sin registro")


class HabitLog(models.Model):
    """Registro diario. done=True: lo hice (bueno) / caí (malo).

    Guarda una copia de las reglas del hábito (tipo, dificultad, atributos) en el
    momento de marcar, para que editar el hábito después no reescriba el pasado.
    """

    habit = models.ForeignKey(Habit, on_delete=models.CASCADE, related_name="logs")
    date = models.DateField("fecha")
    done = models.BooleanField("ocurrió")
    kind = models.CharField(max_length=4, blank=True, default="")
    difficulty = models.CharField(max_length=8, blank=True, default="")
    attr1 = models.CharField(max_length=12, blank=True, default="")
    attr2 = models.CharField(max_length=12, blank=True, default="")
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

    def snapshot_from(self, habit):
        self.kind, self.difficulty, self.attr1, self.attr2 = habit.kind, habit.difficulty, habit.attr1, habit.attr2


class Jornada(models.Model):
    """Día cerrado (inmutable). Guarda el XP acumulado al final del día."""

    player = models.ForeignKey(Player, on_delete=models.CASCADE, related_name="jornadas")
    date = models.DateField()
    result = models.CharField(max_length=3)
    performance = models.FloatField(default=0)
    xp = models.JSONField(default=dict)
    delta = models.JSONField(default=dict)
    bonus = models.FloatField(default=0)
    win_streak = models.PositiveIntegerField(default=0)
    inactive_streak = models.PositiveIntegerField(default=0)
    falls = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["date"]
        constraints = [models.UniqueConstraint(fields=["player", "date"], name="unique_jornada_per_day")]

    def __str__(self):
        return f"{self.player} · {self.date} · {self.result}"
