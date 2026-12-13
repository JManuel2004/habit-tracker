from datetime import timedelta

from django.utils import timezone

GRID_DAYS = 30


def compute_streaks(success_by_date, today):
    """Devuelve (racha_actual, mejor_racha).

    success_by_date: dict {fecha: bool} donde True es un día exitoso.
    La racha actual cuenta días exitosos consecutivos que terminan hoy; si hoy
    aún no se ha marcado, se cuenta desde ayer (el día sigue abierto). Si hoy
    se marcó como fallido, la racha actual es 0.
    """
    one = timedelta(days=1)
    if success_by_date.get(today) is False:
        current = 0
    else:
        cursor = today if success_by_date.get(today) else today - one
        current = 0
        while success_by_date.get(cursor):
            current += 1
            cursor -= one

    best = run = 0
    previous = None
    for day in sorted(d for d, ok in success_by_date.items() if ok):
        run = run + 1 if previous is not None and day - previous == one else 1
        best = max(best, run)
        previous = day
    return current, max(best, current)


def habit_data(habit, today=None):
    today = today or timezone.localdate()
    success = {log.date: habit.success_of(log.done) for log in habit.logs.all()}
    current, best = compute_streaks(success, today)

    def state(day):
        if day in success:
            return "success" if success[day] else "fail"
        return "empty"

    def cell(day):
        st = state(day)
        editable = today - timedelta(days=1) <= day <= today and day >= habit.created_date
        return {"date": day, "state": st, "label": habit.label_for(st), "is_today": day == today, "editable": editable}

    grid = [cell(today - timedelta(days=i)) for i in range(GRID_DAYS - 1, -1, -1)]
    logged = [c for c in grid if c["state"] != "empty"]
    ok = sum(1 for c in logged if c["state"] == "success")
    yesterday = today - timedelta(days=1)
    return {
        "habit": habit,
        "yesterday_state": state(yesterday),
        "yesterday_editable": yesterday >= habit.created_date,
        "today_state": state(today),
        "today_label": habit.label_for(state(today)),
        "current_streak": current,
        "best_streak": best,
        "last7": grid[-7:],
        "grid": grid,
        "rate30": round(100 * ok / len(logged)) if logged else 0,
        "logged30": len(logged),
        "success_total": sum(1 for v in success.values() if v),
        "total_logged": len(success),
    }


def summary(items):
    good = [i for i in items if i["habit"].is_good]
    bad = [i for i in items if not i["habit"].is_good]
    total = len(items)
    success = sum(1 for i in items if i["today_state"] == "success")
    pending = sum(1 for i in items if i["today_state"] == "empty")
    top = max(items, key=lambda i: i["current_streak"], default=None)
    return {
        "total": total,
        "success": success,
        "pending": pending,
        "percent": round(100 * success / total) if total else 0,
        "good_total": len(good),
        "good_done": sum(1 for i in good if i["today_state"] == "success"),
        "bad_total": len(bad),
        "bad_avoided": sum(1 for i in bad if i["today_state"] == "success"),
        "top_streak": top["current_streak"] if top else 0,
        "top_streak_name": top["habit"].name if top and top["current_streak"] else "",
    }
