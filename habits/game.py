"""Motor de juego de Rutigol.

Todo es determinista: el estado del jugador se calcula a partir de los
registros diarios (HabitLog) y de las jornadas ya cerradas (Jornada). Las
funciones de este módulo son puras (sin base de datos) para poder probarlas.
"""
from dataclasses import dataclass, field
from math import exp, log

ATTRS = ["ritmo", "tiro", "pase", "regate", "defensa", "fisico", "mentalidad"]
ATTR_LABELS = {
    "ritmo": "Ritmo",
    "tiro": "Tiro",
    "pase": "Pase",
    "regate": "Regate",
    "defensa": "Defensa",
    "fisico": "Físico",
    "mentalidad": "Mentalidad",
}
ATTR_SHORT = {"ritmo": "RIT", "tiro": "TIR", "pase": "PAS", "regate": "REG", "defensa": "DEF", "fisico": "FIS", "mentalidad": "MEN"}
ATTR_HINTS = {
    "ritmo": "Cardio, caminar, madrugar, puntualidad",
    "tiro": "Enfoque y resultados: estudiar, trabajo profundo, terminar tareas",
    "pase": "Relaciones: llamar a alguien, ayudar, comunicar, trabajar en equipo",
    "regate": "Creatividad: aprender algo nuevo, idiomas, proyectos personales",
    "defensa": "Cuidarte: ahorrar, ordenar, revisar finanzas, salud preventiva",
    "fisico": "Cuerpo: gimnasio, dormir bien, comer sano, tomar agua",
    "mentalidad": "Disciplina: meditar, leer, escribir, controlar impulsos",
}

# Media por posición: cada fila suma 1.
POSITION_WEIGHTS = {
    "POR": {"ritmo": .05, "tiro": .02, "pase": .10, "regate": .03, "defensa": .30, "fisico": .25, "mentalidad": .25},
    "DEF": {"ritmo": .12, "tiro": .03, "pase": .12, "regate": .05, "defensa": .35, "fisico": .23, "mentalidad": .10},
    "MED": {"ritmo": .12, "tiro": .12, "pase": .30, "regate": .18, "defensa": .10, "fisico": .08, "mentalidad": .10},
    "DEL": {"ritmo": .22, "tiro": .30, "pase": .08, "regate": .20, "defensa": .02, "fisico": .10, "mentalidad": .08},
}

# --- Reglas (todas en XP) -------------------------------------------------
BASE_VALUE = 50.0          # todos empiezan igual
MAX_VALUE = 99.0           # techo
FLOOR_VALUE = 40.0         # nunca se baja de aquí
CURVE_K = 150.0            # escala de la curva de rendimientos decrecientes
DIFFICULTY_WEIGHT = {"facil": 1.0, "media": 1.5, "dificil": 2.0}
FULL_SQUAD_WEIGHT = 4.0    # peso de hábitos buenos con el que se llega al presupuesto completo
DAILY_BUDGET = 10.0        # XP máximo por día desde hábitos buenos (antes del bono)
ATTR_DAILY_CAP = 6.0       # XP máximo que un atributo puede ganar en un día
PRIMARY_SHARE = 0.6        # reparto si el hábito tiene 2 atributos (60/40)
STREAK_BONUS_STEP = 0.03   # +3 % por cada victoria seguida anterior
STREAK_BONUS_MAX = 0.15    # tope del bono: +15 %
NO_CAI_XP = 0.75           # XP de Mentalidad por cada "No caí" (por peso)
NO_CAI_DAILY_CAP = 3.0
CAI_XP = 2.5               # XP que resta cada "Caí" (por peso)
PENALTY_DAILY_CAP = 8.0    # lo máximo que se puede perder en un día por caídas
INACTIVITY_GRACE = 2       # días sin marcar que se perdonan
INACTIVITY_XP = 0.5        # desde el 3.er día seguido sin marcar: -0,5 XP por atributo y día
WIN_THRESHOLD = 0.75
DRAW_THRESHOLD = 0.40

RESULT_LABELS = {"V": "Victoria", "E": "Empate", "D": "Derrota", "NP": "No presentado", "DES": "Descanso"}


def value_from_xp(xp):
    """Curva: 50 + 49·(1 − e^(−xp/K)). Asintótica a 99 y con piso en 40."""
    v = BASE_VALUE + (MAX_VALUE - BASE_VALUE) * (1 - exp(-xp / CURVE_K))
    return max(FLOOR_VALUE, min(MAX_VALUE, v))


def xp_for_value(value):
    value = min(value, MAX_VALUE - 1e-9)
    return -CURVE_K * log(1 - (value - BASE_VALUE) / (MAX_VALUE - BASE_VALUE))


MIN_XP = xp_for_value(FLOOR_VALUE)  # ≈ −27,9 XP


def zero_xp():
    return {a: 0.0 for a in ATTRS}


def values_from_xp(xp):
    return {a: value_from_xp(xp.get(a, 0.0)) for a in ATTRS}


def overall(values, position):
    weights = POSITION_WEIGHTS.get(position, POSITION_WEIGHTS["MED"])
    return sum(values[a] * w for a, w in weights.items())


@dataclass(frozen=True)
class Entry:
    """Un hábito activo en un día. done: None sin marcar; True hecho/caí; False no hecho/no caí."""
    kind: str
    difficulty: str
    attr1: str
    attr2: str = ""
    done: object = None

    @property
    def weight(self):
        return DIFFICULTY_WEIGHT.get(self.difficulty, DIFFICULTY_WEIGHT["media"])

    def shares(self):
        if self.attr2 and self.attr2 != self.attr1:
            return [(self.attr1, PRIMARY_SHARE), (self.attr2, 1 - PRIMARY_SHARE)]
        return [(self.attr1, 1.0)]

    @property
    def success(self):
        if self.done is None:
            return False
        return bool(self.done) if self.kind == "good" else not self.done


@dataclass
class DayResult:
    result: str
    performance: float
    xp_after: dict
    delta: dict
    gains: dict = field(default_factory=dict)
    penalties: dict = field(default_factory=dict)
    bonus: float = 0.0
    win_streak: int = 0
    inactive_streak: int = 0
    falls: int = 0


def score_day(entries, xp_before, win_streak=0, inactive_streak=0):
    """Calcula una jornada. Devuelve el XP resultante y el resultado del partido."""
    xp_before = {a: xp_before.get(a, 0.0) for a in ATTRS}
    gains = {a: 0.0 for a in ATTRS}
    penalties = {a: 0.0 for a in ATTRS}
    entries = list(entries)

    if not entries:
        return DayResult("DES", 0.0, dict(xp_before), {a: 0.0 for a in ATTRS}, gains, penalties, 0.0,
                         win_streak, inactive_streak, 0)

    if all(e.done is None for e in entries):
        inactive = inactive_streak + 1
        if inactive > INACTIVITY_GRACE:
            for a in ATTRS:
                penalties[a] = INACTIVITY_XP
        xp_after = {a: max(MIN_XP, xp_before[a] - penalties[a]) if xp_before[a] > MIN_XP else xp_before[a] for a in ATTRS}
        delta = {a: xp_after[a] - xp_before[a] for a in ATTRS}
        return DayResult("NP", 0.0, xp_after, delta, gains, penalties, 0.0, 0, inactive, 0)

    good = [e for e in entries if e.kind == "good"]
    bad = [e for e in entries if e.kind == "bad"]
    w_good = sum(e.weight for e in good)
    w_good_done = sum(e.weight for e in good if e.success)
    bonus = min(STREAK_BONUS_MAX, STREAK_BONUS_STEP * win_streak)

    # 1) Hábitos buenos: presupuesto diario × % cumplido, repartido por atributos.
    if w_good and w_good_done:
        budget = DAILY_BUDGET * min(1.0, w_good / FULL_SQUAD_WEIGHT)
        total = budget * (w_good_done / w_good) * (1 + bonus)
        for e in good:
            if e.success:
                for attr, share in e.shares():
                    gains[attr] += total * (e.weight * share) / w_good_done
    for a in ATTRS:
        gains[a] = min(ATTR_DAILY_CAP, gains[a])

    # 2) Hábitos malos evitados: un poco de Mentalidad (disciplina).
    no_cai = min(NO_CAI_DAILY_CAP, sum(NO_CAI_XP * e.weight for e in bad if e.done is False))
    gains["mentalidad"] = min(ATTR_DAILY_CAP, gains["mentalidad"] + no_cai)

    # 3) Caídas: penalización proporcional con tope diario.
    fell = [e for e in bad if e.done is True]
    raw_penalty = sum(CAI_XP * e.weight for e in fell)
    scale = min(1.0, PENALTY_DAILY_CAP / raw_penalty) if raw_penalty else 0.0
    for e in fell:
        for attr, share in e.shares():
            penalties[attr] += CAI_XP * e.weight * share * scale

    xp_after = {}
    for a in ATTRS:
        net = gains[a] - penalties[a]
        if net < 0:
            xp_after[a] = max(MIN_XP, xp_before[a] + net) if xp_before[a] > MIN_XP else xp_before[a]
        else:
            xp_after[a] = xp_before[a] + net
    delta = {a: xp_after[a] - xp_before[a] for a in ATTRS}

    w_total = w_good + sum(e.weight for e in bad)
    w_success = w_good_done + sum(e.weight for e in bad if e.success)
    performance = w_success / w_total if w_total else 0.0
    if performance >= WIN_THRESHOLD:
        result = "V"
    elif performance >= DRAW_THRESHOLD:
        result = "E"
    else:
        result = "D"
    return DayResult(result, performance, xp_after, delta, gains, penalties, bonus,
                     win_streak + 1 if result == "V" else 0, 0, len(fell))


def fmt_delta(value):
    sign = "+" if value > 0 else "−"
    return f"{sign}{abs(value):.1f}".replace(".", ",")
