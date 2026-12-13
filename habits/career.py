"""Carrera del jugador: une los registros diarios con el motor de juego."""
from collections import defaultdict
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from . import game
from .models import Habit, HabitLog, Jornada, Player

EDIT_WINDOW_DAYS = 1      # se puede marcar hoy y ayer
FORM_DAYS = 7
RANKING_MIN_DAYS = 3


def editable_days(today=None):
    today = today or timezone.localdate()
    return [today - timedelta(days=i) for i in range(EDIT_WINDOW_DAYS, -1, -1)]


def can_log(habit, day, today=None):
    today = today or timezone.localdate()
    if habit.deleted_at:
        return False, "Este hábito fue eliminado."
    if day > today:
        return False, "No se puede marcar el futuro."
    if day < today - timedelta(days=EDIT_WINDOW_DAYS):
        return False, "Solo puedes marcar hoy y ayer: los días anteriores ya están cerrados."
    if day < habit.created_date:
        return False, "Ese día el hábito todavía no existía."
    return True, ""


def _entry(habit, log):
    if log is None:
        return game.Entry(habit.kind, habit.difficulty, habit.attr1, habit.attr2, None)
    return game.Entry(
        log.kind or habit.kind,
        log.difficulty or habit.difficulty,
        log.attr1 or habit.attr1,
        log.attr2 if log.kind else habit.attr2,
        log.done,
    )


def entries_for_day(habits, logs, day):
    return [_entry(h, logs.get((h.pk, day))) for h in habits if h.is_active_on(day)]


def _load(user, start, end):
    habits = list(Habit.objects.filter(user=user))
    logs = {(l.habit_id, l.date): l for l in HabitLog.objects.filter(habit__user=user, date__gte=start, date__lte=end)}
    return habits, logs


def close_jornadas(player, today=None):
    """Congela los días que ya salieron de la ventana de edición (hasta anteayer)."""
    today = today or timezone.localdate()
    end = today - timedelta(days=EDIT_WINDOW_DAYS + 1)
    with transaction.atomic():
        Player.objects.select_for_update().filter(pk=player.pk).first()
        last = player.jornadas.order_by("-date").first()
        start = last.date + timedelta(days=1) if last else player.start_date
        if start > end:
            return 0
        habits, logs = _load(player.user, start, end)
        xp = dict(last.xp) if last else game.zero_xp()
        wins = last.win_streak if last else 0
        inactive = last.inactive_streak if last else 0
        rows = []
        day = start
        while day <= end:
            r = game.score_day(entries_for_day(habits, logs, day), xp, wins, inactive)
            rows.append(Jornada(player=player, date=day, result=r.result, performance=r.performance,
                                xp=r.xp_after, delta=r.delta, bonus=r.bonus, win_streak=r.win_streak,
                                inactive_streak=r.inactive_streak, falls=r.falls))
            xp, wins, inactive = r.xp_after, r.win_streak, r.inactive_streak
            day += timedelta(days=1)
        Jornada.objects.bulk_create(rows, ignore_conflicts=True)
        return len(rows)


class CareerState:
    def __init__(self, player, today, closed, open_days):
        self.player = player
        self.today = today
        self.closed = closed            # lista de Jornada
        self.open_days = open_days      # lista de (fecha, DayResult)
        last_xp = open_days[-1][1].xp_after if open_days else (closed[-1].xp if closed else game.zero_xp())
        self.xp = {a: float(last_xp.get(a, 0.0)) for a in game.ATTRS}
        self.values = game.values_from_xp(self.xp)
        self.overall_exact = game.overall(self.values, player.position)
        self.overall = round(self.overall_exact)
        self.today_result = next((r for d, r in open_days if d == today), None)
        self.yesterday_result = next((r for d, r in open_days if d == today - timedelta(days=1)), None)

    # --- vistas derivadas -------------------------------------------------
    def timeline(self):
        """(fecha, resultado, rendimiento, xp) de todos los días jugados."""
        rows = [(j.date, j.result, j.performance, j.xp) for j in self.closed]
        rows += [(d, r.result, r.performance, r.xp_after) for d, r in self.open_days]
        return rows

    def form(self):
        """Forma: rendimiento medio de los últimos 7 días completos (hasta ayer)."""
        lo = self.today - timedelta(days=FORM_DAYS)
        days = [(d, res, p) for d, res, p, _ in self.timeline() if lo <= d < self.today and res != "DES"]
        if not days:
            return None, 0
        return round(100 * sum(p for _, _, p in days) / len(days)), len(days)

    def recent_results(self, n=5):
        out = []
        for d, res, p, _ in self.timeline():
            if res == "DES":
                continue
            live = d == self.today
            out.append({"date": d, "result": "EJ" if live else res, "label": "En juego" if live else game.RESULT_LABELS[res],
                        "performance": round(100 * p)})
        return out[-n:]

    def evolution(self, days=60):
        lo = self.today - timedelta(days=days)
        pts = [(d, game.overall(game.values_from_xp(xp), self.player.position))
               for d, res, p, xp in self.timeline() if d >= lo]
        return pts

    def attributes(self):
        weights = game.POSITION_WEIGHTS[self.player.position]
        today_delta = {}
        if self.today_result:
            before = game.values_from_xp({a: self.xp[a] - self.today_result.delta[a] for a in game.ATTRS})
            today_delta = {a: self.values[a] - before[a] for a in game.ATTRS}
        rows = []
        for a in game.ATTRS:
            v = self.values[a]
            rows.append({
                "key": a, "label": game.ATTR_LABELS[a], "short": game.ATTR_SHORT[a],
                "value": v, "int": int(v), "progress": round((v - int(v)) * 100),
                "pct": round(100 * (v - game.FLOOR_VALUE) / (game.MAX_VALUE - game.FLOOR_VALUE), 1),
                "weight": round(weights[a] * 100), "key_attr": weights[a] >= 0.2,
                "today": today_delta.get(a, 0.0), "hint": game.ATTR_HINTS[a],
            })
        return rows

    def win_streak(self):
        if self.open_days:
            # La racha "oficial" solo cuenta días cerrados o ayer; hoy sigue en juego.
            for d, r in reversed(self.open_days):
                if d < self.today:
                    return r.win_streak
        return self.closed[-1].win_streak if self.closed else 0


def career_state(player, today=None):
    today = today or timezone.localdate()
    close_jornadas(player, today)
    closed = list(player.jornadas.order_by("date"))
    first_open = max(player.start_date, today - timedelta(days=EDIT_WINDOW_DAYS))
    if closed and closed[-1].date >= first_open:
        first_open = closed[-1].date + timedelta(days=1)
    xp = dict(closed[-1].xp) if closed else game.zero_xp()
    wins = closed[-1].win_streak if closed else 0
    inactive = closed[-1].inactive_streak if closed else 0
    open_days = []
    if first_open <= today:
        habits, logs = _load(player.user, first_open, today)
        day = first_open
        while day <= today:
            entries = entries_for_day(habits, logs, day)
            if day == today and entries and all(e.done is None for e in entries):
                # Hoy todavía no termina: sin marcas no es "no presentado" aún.
                r = game.DayResult("EJ", 0.0, dict(xp), {a: 0.0 for a in game.ATTRS}, win_streak=wins,
                                   inactive_streak=inactive)
            else:
                r = game.score_day(entries, xp, wins, inactive)
            open_days.append((day, r))
            xp, wins, inactive = r.xp_after, r.win_streak, r.inactive_streak
            day += timedelta(days=1)
    return CareerState(player, today, closed, open_days)


def attribute_changes(before, after, threshold=0.05):
    out = []
    for a in game.ATTRS:
        diff = after.values[a] - before.values[a]
        if abs(diff) >= threshold:
            out.append({"attr": a, "label": game.ATTR_LABELS[a], "diff": round(diff, 2), "text": f"{game.fmt_delta(diff)} {game.ATTR_LABELS[a]}"})
    return out


BADGES = [
    ("debut", "Debut", "Jugaste tu primera jornada.", "⚽"),
    ("victoria", "Primera victoria", "Ganaste una jornada (≥ 75 % de rendimiento).", "🏅"),
    ("remontada", "Remontada", "Ganaste justo después de una derrota.", "🔄"),
    ("hat_trick", "Hat-trick", "Tres victorias seguidas.", "🎩"),
    ("semana_perfecta", "Semana perfecta", "Siete victorias seguidas.", "🏆"),
    ("muro", "El muro", "Siete días seguidos sin caer en un hábito malo.", "🧱"),
    ("constancia", "Hierro", "Catorce días seguidos cumpliendo un hábito bueno.", "🔩"),
    ("media_60", "Titular", "Media general de 60 o más.", "⭐"),
    ("media_70", "Figura", "Media general de 70 o más.", "🌟"),
    ("media_80", "Leyenda", "Media general de 80 o más.", "👑"),
]


def badges(state, habit_items=()):
    results = [res for _, res, _, _ in state.timeline() if res not in ("DES", "EJ")]
    earned = set()
    if any(r in ("V", "E", "D") for r in results):
        earned.add("debut")
    if "V" in results:
        earned.add("victoria")
    run = best = 0
    for i, r in enumerate(results):
        run = run + 1 if r == "V" else 0
        best = max(best, run)
        if r == "V" and i and results[i - 1] == "D":
            earned.add("remontada")
    if best >= 3:
        earned.add("hat_trick")
    if best >= 7:
        earned.add("semana_perfecta")
    for item in habit_items:
        if item["best_streak"] >= 7 and not item["habit"].is_good:
            earned.add("muro")
        if item["best_streak"] >= 14 and item["habit"].is_good:
            earned.add("constancia")
    peak = max([game.overall(game.values_from_xp(xp), state.player.position) for *_, xp in state.timeline()] + [state.overall_exact])
    for t in (60, 70, 80):
        if peak >= t:
            earned.add(f"media_{t}")
    return [{"key": k, "name": n, "desc": d, "icon": i, "earned": k in earned} for k, n, d, i in BADGES]


def ranking(today=None, limit=50):
    today = today or timezone.localdate()
    rows = []
    for p in Player.objects.filter(public_ranking=True).select_related("user")[:300]:
        st = career_state(p, today)
        form, played = st.form()
        if form is None or played < RANKING_MIN_DAYS:
            continue
        rows.append({"player": p, "form": form, "played": played, "overall": st.overall})
    rows.sort(key=lambda r: (-r["form"], -r["played"], r["player"].created_at))
    for i, r in enumerate(rows, 1):
        r["pos"] = i
    return rows[:limit]
