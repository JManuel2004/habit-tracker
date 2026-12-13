from datetime import date, timedelta

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import HabitForm, SignupForm
from .models import Habit, HabitLog
from .services import habit_data, summary

MAX_BACKFILL_DAYS = 365


def health(request):
    return HttpResponse("ok", content_type="text/plain")


def _user_habits(user, archived=False):
    return Habit.objects.filter(user=user, archived=archived).prefetch_related("logs")


def _owned(request, pk):
    return get_object_or_404(Habit, pk=pk, user=request.user)


def signup(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    form = SignupForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, "¡Cuenta creada! Empieza registrando tu primer hábito.")
        return redirect("dashboard")
    return render(request, "registration/signup.html", {"form": form})


@login_required
def dashboard(request):
    today = timezone.localdate()
    items = [habit_data(h, today) for h in _user_habits(request.user)]
    return render(request, "habits/dashboard.html", {
        "today": today,
        "good": [i for i in items if i["habit"].is_good],
        "bad": [i for i in items if not i["habit"].is_good],
        "s": summary(items),
    })


@login_required
def archived(request):
    today = timezone.localdate()
    items = [habit_data(h, today) for h in _user_habits(request.user, archived=True)]
    return render(request, "habits/archived.html", {"items": items})


@login_required
def habit_create(request):
    initial = {"kind": request.GET.get("tipo") if request.GET.get("tipo") in ("good", "bad") else "good"}
    form = HabitForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        habit = form.save(commit=False)
        habit.user = request.user
        habit.save()
        messages.success(request, f"Hábito «{habit.name}» creado.")
        return redirect("dashboard")
    return render(request, "habits/habit_form.html", {"form": form, "is_new": True})


@login_required
def habit_edit(request, pk):
    habit = _owned(request, pk)
    form = HabitForm(request.POST or None, instance=habit)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Cambios guardados.")
        return redirect("habit_detail", pk=habit.pk)
    return render(request, "habits/habit_form.html", {"form": form, "is_new": False, "habit": habit})


@login_required
def habit_detail(request, pk):
    habit = _owned(request, pk)
    return render(request, "habits/habit_detail.html", {"h": habit_data(habit), "today": timezone.localdate()})


@login_required
@require_POST
def habit_archive(request, pk):
    habit = _owned(request, pk)
    habit.archived = not habit.archived
    habit.save(update_fields=["archived", "updated_at"])
    if habit.archived:
        messages.info(request, f"«{habit.name}» se archivó. Puedes restaurarlo cuando quieras.")
        return redirect("dashboard")
    messages.success(request, f"«{habit.name}» volvió a tu lista de hoy.")
    return redirect("habit_detail", pk=habit.pk)


@login_required
def habit_delete(request, pk):
    habit = _owned(request, pk)
    if request.method == "POST":
        name = habit.name
        habit.delete()
        messages.success(request, f"«{name}» y su historial fueron eliminados.")
        return redirect("dashboard")
    return render(request, "habits/habit_confirm_delete.html", {"habit": habit})


@login_required
@require_POST
def habit_log(request, pk):
    habit = _owned(request, pk)
    today = timezone.localdate()
    raw_date = request.POST.get("date")
    try:
        day = date.fromisoformat(raw_date) if raw_date else today
    except ValueError:
        return HttpResponseBadRequest("Fecha inválida")
    if day > today or day < today - timedelta(days=MAX_BACKFILL_DAYS):
        return HttpResponseBadRequest("Fecha fuera de rango")

    value = request.POST.get("value")
    log = HabitLog.objects.filter(habit=habit, date=day).first()
    cleared = False
    if value in ("si", "no"):
        want = value == "si"
        if log and log.done == want:
            log.delete()
            cleared = True
        else:
            HabitLog.objects.update_or_create(habit=habit, date=day, defaults={"done": want})
    elif value == "ciclo":
        # Sin registro -> éxito -> fallo -> sin registro
        if log is None:
            HabitLog.objects.create(habit=habit, date=day, done=habit.done_for(True))
        elif habit.success_of(log.done):
            log.done = habit.done_for(False)
            log.save(update_fields=["done", "updated_at"])
        else:
            log.delete()
            cleared = True
    elif value == "borrar":
        if log:
            log.delete()
        cleared = True
    else:
        return HttpResponseBadRequest("Acción inválida")

    if request.headers.get("X-Requested-With") != "fetch":
        if request.POST.get("ctx") == "detail":
            return redirect("habit_detail", pk=habit.pk)
        return redirect("dashboard")

    habit = Habit.objects.prefetch_related("logs").get(pk=habit.pk)
    data = habit_data(habit, today)
    day_state = next((c["state"] for c in data["grid"] if c["date"] == day), "empty")
    if day != today:
        toast = "Día actualizado: " + habit.label_for(day_state).lower() + "."
    elif cleared:
        toast = "Marca eliminada."
    elif day_state == "success":
        streak = data["current_streak"]
        if streak >= 2:
            toast = f"¡Bien! Llevas {streak} días seguidos 🔥"
        else:
            toast = "¡Bien hecho! Día en verde ✅" if habit.is_good else "¡Bien! Hoy no caíste 💪"
    else:
        toast = "Registrado. Mañana es otra oportunidad."

    replace = {}
    if request.POST.get("ctx") == "detail":
        replace["#habit-panel"] = render_to_string("habits/partials/habit_panel.html", {"h": data}, request)
    else:
        replace[f"#habit-{habit.pk}"] = render_to_string("habits/partials/habit_card.html", {"h": data}, request)
        if not habit.archived:
            items = [habit_data(h, today) for h in _user_habits(request.user)]
            replace["#summary"] = render_to_string("habits/partials/summary.html", {"s": summary(items)}, request)
    return JsonResponse({"replace": replace, "toast": toast, "state": day_state})
