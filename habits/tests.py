from datetime import date, timedelta

from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Habit, HabitLog
from .services import compute_streaks, habit_data, summary

TODAY = date(2026, 12, 13)


def d(n):
    """Fecha n días antes de TODAY."""
    return TODAY - timedelta(days=n)


class StreakLogicTests(TestCase):
    def test_empty(self):
        self.assertEqual(compute_streaks({}, TODAY), (0, 0))

    def test_streak_including_today(self):
        s = {d(0): True, d(1): True, d(2): True, d(4): True}
        self.assertEqual(compute_streaks(s, TODAY), (3, 3))

    def test_today_unmarked_counts_from_yesterday(self):
        s = {d(1): True, d(2): True}
        self.assertEqual(compute_streaks(s, TODAY), (2, 2))

    def test_today_failed_resets_current(self):
        s = {d(0): False, d(1): True, d(2): True}
        self.assertEqual(compute_streaks(s, TODAY), (0, 2))

    def test_gap_breaks_streak(self):
        s = {d(0): True, d(2): True, d(3): True, d(4): True, d(5): True}
        self.assertEqual(compute_streaks(s, TODAY), (1, 4))

    def test_failure_in_middle_breaks_best(self):
        s = {d(5): True, d(4): True, d(3): False, d(2): True, d(1): True, d(0): True}
        self.assertEqual(compute_streaks(s, TODAY), (3, 3))

    def test_yesterday_missing_and_today_unmarked(self):
        s = {d(2): True, d(3): True}
        self.assertEqual(compute_streaks(s, TODAY), (0, 2))


class ModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("ana", password="clave-segura-123")

    def test_good_and_bad_success_semantics(self):
        good = Habit.objects.create(user=self.user, name="Leer", kind=Habit.GOOD)
        bad = Habit.objects.create(user=self.user, name="Fumar", kind=Habit.BAD)
        self.assertTrue(good.success_of(True))
        self.assertFalse(good.success_of(False))
        self.assertFalse(bad.success_of(True))   # caí
        self.assertTrue(bad.success_of(False))   # no caí
        self.assertEqual(good.label_for("success"), "Hecho")
        self.assertEqual(good.label_for("fail"), "No hecho")
        self.assertEqual(bad.label_for("success"), "No caí")
        self.assertEqual(bad.label_for("fail"), "Caí")

    def test_unique_log_per_day(self):
        h = Habit.objects.create(user=self.user, name="Agua")
        HabitLog.objects.create(habit=h, date=TODAY, done=True)
        with self.assertRaises(IntegrityError), transaction.atomic():
            HabitLog.objects.create(habit=h, date=TODAY, done=False)

    def test_habit_data_for_bad_habit(self):
        h = Habit.objects.create(user=self.user, name="Celular", kind=Habit.BAD)
        HabitLog.objects.create(habit=h, date=d(0), done=False)  # no caí
        HabitLog.objects.create(habit=h, date=d(1), done=False)
        HabitLog.objects.create(habit=h, date=d(2), done=True)   # caí
        data = habit_data(h, TODAY)
        self.assertEqual(data["today_state"], "success")
        self.assertEqual(data["current_streak"], 2)
        self.assertEqual(data["best_streak"], 2)
        self.assertEqual(len(data["grid"]), 30)
        self.assertEqual(len(data["last7"]), 7)
        self.assertEqual(data["rate30"], 67)

    def test_summary(self):
        g = Habit.objects.create(user=self.user, name="Leer", kind=Habit.GOOD)
        b = Habit.objects.create(user=self.user, name="Fumar", kind=Habit.BAD)
        HabitLog.objects.create(habit=g, date=TODAY, done=True)
        items = [habit_data(g, TODAY), habit_data(b, TODAY)]
        s = summary(items)
        self.assertEqual((s["total"], s["success"], s["pending"], s["percent"]), (2, 1, 1, 50))
        self.assertEqual(s["good_done"], 1)
        self.assertEqual(s["bad_avoided"], 0)


class ViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("jose", password="clave-segura-123", first_name="Jose")
        self.other = User.objects.create_user("otro", password="clave-segura-123")
        self.client.login(username="jose", password="clave-segura-123")
        self.today = timezone.localdate()

    def test_login_required(self):
        self.client.logout()
        r = self.client.get(reverse("dashboard"))
        self.assertEqual(r.status_code, 302)
        self.assertIn(reverse("login"), r["Location"])

    def test_login_and_signup_pages(self):
        self.client.logout()
        self.assertContains(self.client.get(reverse("login")), "Bienvenido de nuevo")
        self.assertContains(self.client.get(reverse("signup")), "Crea tu cuenta")

    def test_health(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse("health")).content, b"ok")

    def test_signup_creates_user_and_logs_in(self):
        self.client.logout()
        r = self.client.post(reverse("signup"), {
            "first_name": "Laura", "username": "laura",
            "password1": "Habitos-2026-xyz", "password2": "Habitos-2026-xyz",
        })
        self.assertRedirects(r, reverse("dashboard"))
        self.assertTrue(User.objects.filter(username="laura").exists())
        self.assertContains(self.client.get(reverse("dashboard")), "Hola, Laura")

    def test_create_habit(self):
        r = self.client.post(reverse("habit_create"), {
            "name": "Leer 20 minutos", "description": "", "kind": "good", "icon": "📚", "color": "azul",
        })
        self.assertRedirects(r, reverse("dashboard"))
        h = Habit.objects.get(name="Leer 20 minutos")
        self.assertEqual(h.user, self.user)
        self.assertContains(self.client.get(reverse("dashboard")), "Leer 20 minutos")

    def test_dashboard_isolation(self):
        Habit.objects.create(user=self.other, name="Secreto del otro")
        Habit.objects.create(user=self.user, name="Mío")
        r = self.client.get(reverse("dashboard"))
        self.assertContains(r, "Mío")
        self.assertNotContains(r, "Secreto del otro")

    def test_cannot_touch_other_users_habit(self):
        h = Habit.objects.create(user=self.other, name="Ajeno")
        self.assertEqual(self.client.get(reverse("habit_detail", args=[h.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("habit_log", args=[h.pk]), {"value": "si"}).status_code, 404)
        self.assertEqual(self.client.post(reverse("habit_delete", args=[h.pk])).status_code, 404)
        self.assertFalse(HabitLog.objects.exists())

    def test_toggle_good_habit_ajax(self):
        h = Habit.objects.create(user=self.user, name="Correr", kind=Habit.GOOD)
        url = reverse("habit_log", args=[h.pk])
        r = self.client.post(url, {"value": "si", "ctx": "dashboard"}, HTTP_X_REQUESTED_WITH="fetch")
        self.assertEqual(r.status_code, 200)
        payload = r.json()
        self.assertEqual(payload["state"], "success")
        self.assertIn(f"#habit-{h.pk}", payload["replace"])
        self.assertIn("#summary", payload["replace"])
        self.assertTrue(HabitLog.objects.get(habit=h, date=self.today).done)
        # Cambiar a "No hecho"
        r = self.client.post(url, {"value": "no"}, HTTP_X_REQUESTED_WITH="fetch")
        self.assertEqual(r.json()["state"], "fail")
        self.assertFalse(HabitLog.objects.get(habit=h, date=self.today).done)
        # Volver a tocar el mismo botón lo desmarca
        r = self.client.post(url, {"value": "no"}, HTTP_X_REQUESTED_WITH="fetch")
        self.assertEqual(r.json()["state"], "empty")
        self.assertFalse(HabitLog.objects.filter(habit=h).exists())

    def test_toggle_bad_habit(self):
        h = Habit.objects.create(user=self.user, name="Fumar", kind=Habit.BAD)
        url = reverse("habit_log", args=[h.pk])
        r = self.client.post(url, {"value": "no"}, HTTP_X_REQUESTED_WITH="fetch")  # No caí
        self.assertEqual(r.json()["state"], "success")
        r = self.client.post(url, {"value": "si"}, HTTP_X_REQUESTED_WITH="fetch")  # Caí
        self.assertEqual(r.json()["state"], "fail")

    def test_toggle_without_js_redirects(self):
        h = Habit.objects.create(user=self.user, name="Agua")
        r = self.client.post(reverse("habit_log", args=[h.pk]), {"value": "si"})
        self.assertRedirects(r, reverse("dashboard"))

    def test_cycle_past_day_from_detail(self):
        h = Habit.objects.create(user=self.user, name="Meditar", kind=Habit.BAD)
        url = reverse("habit_log", args=[h.pk])
        past = (self.today - timedelta(days=3)).isoformat()
        states = []
        for _ in range(3):
            r = self.client.post(url, {"value": "ciclo", "date": past, "ctx": "detail"}, HTTP_X_REQUESTED_WITH="fetch")
            self.assertIn("#habit-panel", r.json()["replace"])
            states.append(r.json()["state"])
        self.assertEqual(states, ["success", "fail", "empty"])

    def test_future_or_invalid_date_rejected(self):
        h = Habit.objects.create(user=self.user, name="Agua")
        url = reverse("habit_log", args=[h.pk])
        future = (self.today + timedelta(days=1)).isoformat()
        self.assertEqual(self.client.post(url, {"value": "si", "date": future}).status_code, 400)
        self.assertEqual(self.client.post(url, {"value": "si", "date": "ayer"}).status_code, 400)
        self.assertEqual(self.client.post(url, {"value": "quizas"}).status_code, 400)

    def test_edit_archive_restore_delete(self):
        h = Habit.objects.create(user=self.user, name="Viejo nombre")
        r = self.client.post(reverse("habit_edit", args=[h.pk]), {
            "name": "Nuevo nombre", "description": "x", "kind": "bad", "icon": "🚭", "color": "rosa",
        })
        self.assertRedirects(r, reverse("habit_detail", args=[h.pk]))
        h.refresh_from_db()
        self.assertEqual((h.name, h.kind), ("Nuevo nombre", "bad"))

        self.client.post(reverse("habit_archive", args=[h.pk]))
        h.refresh_from_db()
        self.assertTrue(h.archived)
        self.assertNotContains(self.client.get(reverse("dashboard")), f'id="habit-{h.pk}"')
        self.assertContains(self.client.get(reverse("archived")), "Nuevo nombre")

        self.client.post(reverse("habit_archive", args=[h.pk]))
        h.refresh_from_db()
        self.assertFalse(h.archived)

        HabitLog.objects.create(habit=h, date=self.today, done=True)
        self.assertContains(self.client.get(reverse("habit_delete", args=[h.pk])), "Eliminar")
        r = self.client.post(reverse("habit_delete", args=[h.pk]))
        self.assertRedirects(r, reverse("dashboard"))
        self.assertFalse(Habit.objects.filter(pk=h.pk).exists())
        self.assertFalse(HabitLog.objects.exists())

    def test_detail_page_renders_grid(self):
        h = Habit.objects.create(user=self.user, name="Leer")
        r = self.client.get(reverse("habit_detail", args=[h.pk]))
        self.assertContains(r, "Últimos 30 días")
        self.assertEqual(r.content.decode().count('class="cell cell-'), 30)
