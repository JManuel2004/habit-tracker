from datetime import date, timedelta
from functools import wraps

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import HttpResponse, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import career, charts, game
from .forms import HabitForm, PlayerForm, SignupForm
from .models import MAX_ACTIVE_HABITS, Habit, HabitLog, Player
from .services import habit_data


def health(request):
    return HttpResponse("ok", content_type="text/plain")


def player_required(view):
    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        player = Player.objects.filter(user=request.user).first()
        if player is None:
            if request.headers.get("X-Requested-With") == "fetch":
                return JsonResponse({"error": "Crea tu jugador primero."}, status=409)
            messages.info(request, "Primero crea tu jugador: es tu carta para toda la temporada.")
            return redirect("player_create")
        request.player = player
        return view(request, *args, **kwargs)
    return wrapper


def _habits(user, archived=False):
    return Habit.objects.filter(user=user, archived=archived, deleted_at__isnull=True).prefetch_related("logs")


def _owned(request, pk):
    return get_object_or_404(Habit, pk=pk, user=request.user, deleted_at__isnull=True)


def signup(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    form = SignupForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, "¡Cuenta creada! Ahora diseña a tu jugador.")
        return redirect("player_create")
    return render(request, "registration/signup.html", {"form": form})


def reglamento(request):
    return render(request, "game/reglamento.html", {
        "g": game,
        "attrs": [(game.ATTR_LABELS[a], game.ATTR_HINTS[a]) for a in game.ATTRS],
        "weights": [(pos, label, [round(game.POSITION_WEIGHTS[pos][a] * 100) for a in game.ATTRS])
                    for pos, label in (("POR", "Portero"), ("DEF", "Defensa"), ("MED", "Mediocampista"), ("DEL", "Delantero"))],
        "attr_short": [game.ATTR_SHORT[a] for a in game.ATTRS],
        "curve": [(v, round(game.xp_for_value(v + 5) - game.xp_for_value(v), 1)) for v in (50, 60, 70, 80, 90)],
        "max_habits": MAX_ACTIVE_HABITS,
    })


# --- Jugador ------------------------------------------------------------------

def _kit_context(player=None):
    from .models import KIT_COLORS
    return {"kit_colors": KIT_COLORS}


@login_required
def player_create(request):
    if Player.objects.filter(user=request.user).exists():
        return redirect("player_profile")
    initial = {"name": request.user.first_name or request.user.username, "number": 10, "kit_primary": "#2563eb",
               "kit_secondary": "#ffffff", "kit_style": "lisa", "position": "MED", "foot": "derecho", "country": "CO"}
    form = PlayerForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        player = form.save(commit=False)
        player.user = request.user
        player.start_date = timezone.localdate()
        player.save()
        messages.success(request, f"¡Bienvenido a Rutigol, {player.name}! Todos arrancan con 50 en cada atributo.")
        return redirect("dashboard")
    return render(request, "game/player_form.html", {"form": form, "is_new": True, **_kit_context()})


@player_required
def player_edit(request):
    form = PlayerForm(request.POST or None, instance=request.player)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Jugador actualizado.")
        return redirect("player_profile")
    return render(request, "game/player_form.html", {"form": form, "is_new": False, "player": request.player, **_kit_context()})


@player_required
def player_profile(request):
    player = request.player
    state = career.career_state(player)
    items = [habit_data(h) for h in _habits(request.user)]
    form_pct, played = state.form()
    timeline = [t for t in state.timeline() if t[1] != "DES"]
    jornadas = [{"date": d, "result": ("EJ" if d == state.today and r in ("EJ", "V", "E", "D") else r),
                 "label": "En juego" if d == state.today else game.RESULT_LABELS.get(r, r),
                 "performance": round(p * 100)} for d, r, p, _ in reversed(timeline[-10:])]
    return render(request, "game/player_profile.html", {
        "player": player, "state": state, "attrs": state.attributes(), "radar": charts.radar(state.values),
        "chart": charts.line_chart(state.evolution()), "badges": career.badges(state, items),
        "form_pct": form_pct, "played": played, "recent": state.recent_results(), "jornadas": jornadas,
        "win_streak": state.win_streak(),
    })


@player_required
@require_POST
def ranking_toggle(request):
    p = request.player
    p.public_ranking = not p.public_ranking
    p.save(update_fields=["public_ranking", "updated_at"])
    messages.success(request, "Ahora apareces en el ranking." if p.public_ranking else "Ya no apareces en el ranking.")
    return redirect("ranking")


@player_required
def ranking(request):
    return render(request, "game/ranking.html", {"rows": career.ranking(), "player": request.player,
                                                  "min_days": career.RANKING_MIN_DAYS})


# --- Panel diario ---------------------------------------------------------------

def _hero_context(request, state):
    form_pct, played = state.form()
    return {"player": request.player, "state": state, "attrs": state.attributes(), "form_pct": form_pct,
            "recent": state.recent_results(), "win_streak": state.win_streak(),
            "next_bonus": min(game.STREAK_BONUS_MAX, game.STREAK_BONUS_STEP * state.win_streak())}


@player_required
def dashboard(request):
    today = timezone.localdate()
    view_day = today - timedelta(days=1) if request.GET.get("dia") == "ayer" else today
    state = career.career_state(request.player, today)
    items = [habit_data(h, today) for h in _habits(request.user)]
    for i in items:
        i["day_state"] = i["yesterday_state"] if view_day != today else i["today_state"]
        i["day_editable"] = i["yesterday_editable"] if view_day != today else True
    return render(request, "habits/dashboard.html", {
        "today": today, "view_day": view_day, "is_yesterday": view_day != today,
        "good": [i for i in items if i["habit"].is_good],
        "bad": [i for i in items if not i["habit"].is_good],
        "max_habits": MAX_ACTIVE_HABITS,
        "active_count": len(items),
        **_hero_context(request, state),
    })


@player_required
def archived(request):
    items = [habit_data(h) for h in _habits(request.user, archived=True)]
    return render(request, "habits/archived.html", {"items": items})


@player_required
def habit_create(request):
    active = Habit.objects.filter(user=request.user, archived=False, deleted_at__isnull=True).count()
    if active >= MAX_ACTIVE_HABITS:
        messages.error(request, f"Tu plantilla está llena: máximo {MAX_ACTIVE_HABITS} hábitos activos. Archiva uno para fichar otro.")
        return redirect("dashboard")
    kind = request.GET.get("tipo") if request.GET.get("tipo") in ("good", "bad") else "good"
    initial = {"kind": kind, "difficulty": "media", "attr1": "fisico" if kind == "good" else "mentalidad"}
    form = HabitForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        habit = form.save(commit=False)
        habit.user = request.user
        habit.rules_confirmed = True
        habit.save()
        messages.success(request, f"Fichaste «{habit.name}». Cuenta desde hoy.")
        return redirect("dashboard")
    return render(request, "habits/habit_form.html", {"form": form, "is_new": True, "locked": False, "hints": game.ATTR_HINTS})


@player_required
def habit_edit(request, pk):
    habit = _owned(request, pk)
    locked = habit.rules_locked()
    form = HabitForm(request.POST or None, instance=habit, locked=locked)
    if request.method == "POST" and form.is_valid():
        h = form.save(commit=False)
        h.rules_confirmed = True
        h.save()
        messages.success(request, "Cambios guardados.")
        return redirect("habit_detail", pk=habit.pk)
    return render(request, "habits/habit_form.html", {"form": form, "is_new": False, "habit": habit, "locked": locked,
                                                      "hints": game.ATTR_HINTS})


@player_required
def habit_detail(request, pk):
    habit = _owned(request, pk)
    return render(request, "habits/habit_detail.html", {"h": habit_data(habit), "today": timezone.localdate()})


@player_required
@require_POST
def habit_archive(request, pk):
    habit = _owned(request, pk)
    career.close_jornadas(request.player)
    habit.archived = not habit.archived
    habit.archived_at = timezone.now() if habit.archived else None
    habit.save(update_fields=["archived", "archived_at", "updated_at"])
    if habit.archived:
        messages.info(request, f"«{habit.name}» pasó a la banca. Cuenta hasta el final de hoy y luego deja de contar.")
        return redirect("dashboard")
    messages.success(request, f"«{habit.name}» volvió a la convocatoria.")
    return redirect("habit_detail", pk=habit.pk)


@player_required
def habit_delete(request, pk):
    habit = _owned(request, pk)
    if request.method == "POST":
        career.close_jornadas(request.player)
        habit.deleted_at = timezone.now()
        habit.save(update_fields=["deleted_at", "updated_at"])
        messages.success(request, f"«{habit.name}» salió del club. Lo ya ganado o perdido se mantiene.")
        return redirect("dashboard")
    return render(request, "habits/habit_confirm_delete.html", {"habit": habit})


@player_required
@require_POST
def habit_log(request, pk):
    habit = _owned(request, pk)
    today = timezone.localdate()
    raw_date = request.POST.get("date")
    try:
        day = date.fromisoformat(raw_date) if raw_date else today
    except ValueError:
        return HttpResponseBadRequest("Fecha inválida")
    ok, reason = career.can_log(habit, day, today)
    if not ok:
        if request.headers.get("X-Requested-With") == "fetch":
            return JsonResponse({"error": reason}, status=400)
        return HttpResponseBadRequest(reason)
    value = request.POST.get("value")
    if value not in ("si", "no", "ciclo", "borrar"):
        return HttpResponseBadRequest("Acción inválida")

    before = career.career_state(request.player, today)
    cleared = False
    with transaction.atomic():
        log = HabitLog.objects.select_for_update().filter(habit=habit, date=day).first()
        if value in ("si", "no"):
            want = value == "si"
            if log and log.done == want:
                log.delete()
                cleared = True
            else:
                log = log or HabitLog(habit=habit, date=day)
                log.done = want
                log.snapshot_from(habit)
                log.save()
        elif value == "ciclo":
            if log is None:
                log = HabitLog(habit=habit, date=day, done=habit.done_for(True))
                log.snapshot_from(habit)
                log.save()
            elif habit.success_of(log.done):
                log.done = habit.done_for(False)
                log.snapshot_from(habit)
                log.save()
            else:
                log.delete()
                cleared = True
        else:
            if log:
                log.delete()
            cleared = True
    after = career.career_state(request.player, today)
    changes = career.attribute_changes(before, after)

    if request.headers.get("X-Requested-With") != "fetch":
        if request.POST.get("ctx") == "detail":
            return redirect("habit_detail", pk=habit.pk)
        return redirect("dashboard" if day == today else "/?dia=ayer")

    habit = Habit.objects.prefetch_related("logs").get(pk=habit.pk)
    data = habit_data(habit, today)
    day_state = next((c["state"] for c in data["grid"] if c["date"] == day), "empty")
    data["day_state"] = day_state
    data["day_editable"] = True
    if cleared:
        toast = "Marca eliminada."
    elif day_state == "success":
        toast = "¡Golazo! Hábito cumplido ⚽" if habit.is_good else "¡Defensa firme! No caíste 🧱"
    else:
        toast = "Registrado. Mañana hay revancha." if habit.is_good else "Tarjeta amarilla: caíste. Se recupera 💪"
    if after.overall != before.overall:
        toast += f" · Media {before.overall} → {after.overall}"

    replace = {}
    if request.POST.get("ctx") == "detail":
        replace["#habit-panel"] = render_to_string("habits/partials/habit_panel.html", {"h": data}, request)
    else:
        replace[f"#habit-{habit.pk}"] = render_to_string(
            "habits/partials/habit_card.html", {"h": data, "view_day": day, "is_yesterday": day != today}, request)
        replace["#hero"] = render_to_string("game/partials/hero.html", _hero_context(request, after), request)
    return JsonResponse({"replace": replace, "toast": toast, "state": day_state, "changes": changes,
                         "overall": after.overall, "values": {a: round(v, 2) for a, v in after.values.items()}})
