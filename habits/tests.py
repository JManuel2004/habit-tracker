from datetime import date, timedelta

from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from . import career, game
from .game import Entry, score_day
from .models import Habit, HabitLog, Jornada, Player
from .services import compute_streaks, habit_data

TODAY = date(2026, 12, 13)


def d(n):
    return TODAY - timedelta(days=n)


def good(diff="media", a1="fisico", a2="", done=None):
    return Entry("good", diff, a1, a2, done)


def bad(diff="media", a1="mentalidad", a2="", done=None):
    return Entry("bad", diff, a1, a2, done)


# ----------------------------------------------------------------------------
# Rachas (lógica original)
# ----------------------------------------------------------------------------
class StreakLogicTests(TestCase):
    def test_empty(self):
        self.assertEqual(compute_streaks({}, TODAY), (0, 0))

    def test_streak_including_today(self):
        self.assertEqual(compute_streaks({d(0): True, d(1): True, d(2): True, d(4): True}, TODAY), (3, 3))

    def test_today_unmarked_counts_from_yesterday(self):
        self.assertEqual(compute_streaks({d(1): True, d(2): True}, TODAY), (2, 2))

    def test_today_failed_resets_current(self):
        self.assertEqual(compute_streaks({d(0): False, d(1): True, d(2): True}, TODAY), (0, 2))

    def test_gap_breaks_streak(self):
        self.assertEqual(compute_streaks({d(0): True, d(2): True, d(3): True, d(4): True, d(5): True}, TODAY), (1, 4))


# ----------------------------------------------------------------------------
# Motor de juego (puro)
# ----------------------------------------------------------------------------
class CurveTests(TestCase):
    def test_start_cap_floor(self):
        self.assertAlmostEqual(game.value_from_xp(0), 50.0)
        self.assertLess(game.value_from_xp(10_000), 99.0001)
        self.assertGreaterEqual(game.value_from_xp(-10_000), 40.0)
        self.assertAlmostEqual(game.value_from_xp(game.MIN_XP), 40.0, places=6)

    def test_monotonic_and_inverse(self):
        prev = -1
        for xp in range(0, 800, 10):
            v = game.value_from_xp(xp)
            self.assertGreater(v, prev)
            prev = v
        for v in (45, 55, 70, 90):
            self.assertAlmostEqual(game.value_from_xp(game.xp_for_value(v)), v, places=6)

    def test_diminishing_returns(self):
        low = game.xp_for_value(55) - game.xp_for_value(50)
        high = game.xp_for_value(90) - game.xp_for_value(85)
        self.assertGreater(high, 3 * low)

    def test_overall_weights_sum_to_one(self):
        for pos, w in game.POSITION_WEIGHTS.items():
            self.assertAlmostEqual(sum(w.values()), 1.0, places=9, msg=pos)
            self.assertEqual(set(w), set(game.ATTRS))
        self.assertAlmostEqual(game.overall(game.values_from_xp(game.zero_xp()), "DEL"), 50.0)


class ScoreDayTests(TestCase):
    def total_gain(self, r):
        return sum(r.gains.values())

    def test_single_habit_partial_budget(self):
        r = score_day([good("media", done=True)], game.zero_xp())
        # 10 × min(1, 1,5/4) × 1 = 3,75 XP
        self.assertAlmostEqual(r.gains["fisico"], 3.75)
        self.assertEqual(r.result, "V")

    def test_more_habits_do_not_inflate_budget(self):
        four = score_day([good("facil", a1=a, done=True) for a in ("ritmo", "tiro", "pase", "regate")], game.zero_xp())
        twelve = score_day([good("facil", a1=game.ATTRS[i % 6], done=True) for i in range(12)], game.zero_xp())
        self.assertAlmostEqual(self.total_gain(four), game.DAILY_BUDGET)
        self.assertAlmostEqual(self.total_gain(twelve), game.DAILY_BUDGET)

    def test_completion_ratio_scales_gain(self):
        entries = [good("dificil", a1="ritmo", done=True), good("dificil", a1="tiro", done=False),
                   good("dificil", a1="pase", done=None), good("dificil", a1="regate", done=None)]
        r = score_day(entries, game.zero_xp())
        self.assertAlmostEqual(self.total_gain(r), game.DAILY_BUDGET * 0.25)
        self.assertEqual(r.result, "D")

    def test_attribute_daily_cap(self):
        r = score_day([good("dificil", a1="fisico", done=True) for _ in range(4)], game.zero_xp())
        self.assertAlmostEqual(r.gains["fisico"], game.ATTR_DAILY_CAP)

    def test_two_attributes_split_60_40(self):
        r = score_day([good("dificil", a1="fisico", a2="ritmo", done=True)], game.zero_xp())
        total = game.DAILY_BUDGET * min(1, 2 / game.FULL_SQUAD_WEIGHT)
        self.assertAlmostEqual(r.gains["fisico"], total * 0.6)
        self.assertAlmostEqual(r.gains["ritmo"], total * 0.4)

    def test_streak_bonus_is_capped(self):
        entries = [good("facil", a1=a, done=True) for a in ("ritmo", "tiro", "pase", "regate")]
        r = score_day(entries, game.zero_xp(), win_streak=40)
        self.assertAlmostEqual(r.bonus, game.STREAK_BONUS_MAX)
        self.assertAlmostEqual(self.total_gain(r), game.DAILY_BUDGET * (1 + game.STREAK_BONUS_MAX))

    def test_no_cai_gives_capped_mentalidad(self):
        r = score_day([bad("dificil", done=False) for _ in range(5)], game.zero_xp())
        self.assertAlmostEqual(r.gains["mentalidad"], game.NO_CAI_DAILY_CAP)
        self.assertEqual(r.result, "V")

    def test_fall_penalty_capped_and_floored(self):
        r = score_day([bad("dificil", a1="fisico", done=True) for _ in range(5)], game.zero_xp())
        self.assertAlmostEqual(r.penalties["fisico"], game.PENALTY_DAILY_CAP)
        self.assertAlmostEqual(r.delta["fisico"], -game.PENALTY_DAILY_CAP)
        xp = game.zero_xp()
        for _ in range(30):
            xp = score_day([bad("dificil", a1="fisico", done=True)], xp).xp_after
        self.assertAlmostEqual(xp["fisico"], game.MIN_XP)
        self.assertAlmostEqual(game.value_from_xp(xp["fisico"]), game.FLOOR_VALUE)

    def test_penalty_is_recoverable(self):
        xp = score_day([bad("media", a1="fisico", done=True)], game.zero_xp()).xp_after
        lost = -xp["fisico"]
        days = 0
        while xp["fisico"] < 0:
            xp = score_day([good("media", a1="fisico", done=True), good("media", a1="fisico", done=True),
                            good("facil", a1="fisico", done=True)], xp).xp_after
            days += 1
        self.assertLessEqual(days, 2, f"perdió {lost} XP y tardó {days} días")

    def test_unmarked_day_and_mild_decay(self):
        xp = {a: 20.0 for a in game.ATTRS}
        inactive, results = 0, []
        for _ in range(4):
            r = score_day([good()], xp, inactive_streak=inactive)
            results.append((r.result, r.delta["fisico"]))
            xp, inactive = r.xp_after, r.inactive_streak
        self.assertEqual([x[0] for x in results], ["NP"] * 4)
        self.assertEqual([x[1] for x in results], [0, 0, -game.INACTIVITY_XP, -game.INACTIVITY_XP])

    def test_rest_day_changes_nothing(self):
        r = score_day([], {a: 5.0 for a in game.ATTRS}, win_streak=3, inactive_streak=1)
        self.assertEqual(r.result, "DES")
        self.assertEqual(r.win_streak, 3)
        self.assertTrue(all(v == 0 for v in r.delta.values()))

    def test_result_thresholds(self):
        def res(done_count, total=4):
            return score_day([good("facil", done=i < done_count) for i in range(total)], game.zero_xp()).result
        self.assertEqual(res(3), "V")
        self.assertEqual(res(2), "E")
        self.assertEqual(res(1), "D")

    def test_deterministic(self):
        entries = [good("media", "tiro", "pase", True), bad("facil", "defensa", "", True), bad("media", done=False)]
        a = score_day(entries, {x: 3.0 for x in game.ATTRS}, 2, 0)
        b = score_day(list(entries), {x: 3.0 for x in game.ATTRS}, 2, 0)
        self.assertEqual(a.xp_after, b.xp_after)
        self.assertEqual(a.result, b.result)


# ----------------------------------------------------------------------------
# Carrera (con base de datos)
# ----------------------------------------------------------------------------
class CareerBase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("jose", password="clave-segura-123", first_name="Jose")
        self.today = timezone.localdate()
        self.player = Player.objects.create(user=self.user, name="J. Cardona", number=7, position="DEL",
                                            start_date=self.today)
        self.client.login(username="jose", password="clave-segura-123")

    def habit(self, name="Gym", kind="good", a1="fisico", a2="", diff="media", days_ago=0):
        h = Habit.objects.create(user=self.user, name=name, kind=kind, attr1=a1, attr2=a2, difficulty=diff)
        if days_ago:
            Habit.objects.filter(pk=h.pk).update(created_at=timezone.now() - timedelta(days=days_ago))
            h.refresh_from_db()
        return h

    def mark(self, h, value, day=None, ajax=True):
        data = {"value": value, "ctx": "dashboard"}
        if day:
            data["date"] = day.isoformat()
        kw = {"HTTP_X_REQUESTED_WITH": "fetch"} if ajax else {}
        return self.client.post(reverse("habit_log", args=[h.pk]), data, **kw)

    def state(self):
        return career.career_state(Player.objects.get(pk=self.player.pk))


class CareerTests(CareerBase):
    def test_marking_raises_attribute_and_reports_changes(self):
        h = self.habit()
        r = self.mark(h, "si")
        self.assertEqual(r.status_code, 200)
        payload = r.json()
        self.assertEqual(payload["state"], "success")
        attrs = {c["attr"] for c in payload["changes"]}
        self.assertEqual(attrs, {"fisico"})
        self.assertIn("Físico", payload["changes"][0]["text"])
        self.assertIn("#hero", payload["replace"])
        self.assertGreater(self.state().values["fisico"], 50)

    def test_toggle_farming_is_impossible(self):
        h = self.habit()
        self.mark(h, "si")
        once = self.state().xp
        for _ in range(6):
            self.mark(h, "si")   # desmarca
            self.mark(h, "si")   # marca
        self.assertEqual(self.state().xp, once)
        self.mark(h, "si")
        self.assertEqual(self.state().xp, game.zero_xp())

    def test_edit_window(self):
        h = self.habit(days_ago=5)
        self.player.start_date = self.today - timedelta(days=5)
        self.player.save()
        self.assertEqual(self.mark(h, "si", self.today - timedelta(days=1)).status_code, 200)
        r = self.mark(h, "si", self.today - timedelta(days=2))
        self.assertEqual(r.status_code, 400)
        self.assertIn("hoy y ayer", r.json()["error"])
        self.assertEqual(self.mark(h, "si", self.today + timedelta(days=1)).status_code, 400)

    def test_cannot_backfill_before_habit_existed(self):
        h = self.habit()
        r = self.mark(h, "si", self.today - timedelta(days=1))
        self.assertEqual(r.status_code, 400)

    def test_closed_jornadas_are_frozen(self):
        self.player.start_date = self.today - timedelta(days=6)
        self.player.save()
        h = self.habit(days_ago=6)
        for n in range(2, 7):
            HabitLog.objects.create(habit=h, date=self.today - timedelta(days=n), done=True, kind="good",
                                    difficulty="media", attr1="fisico")
        st = self.state()
        self.assertEqual(Jornada.objects.filter(player=self.player).count(), 5)
        self.assertTrue(all(j.result == "V" for j in st.closed))
        frozen = dict(st.xp)
        HabitLog.objects.filter(habit=h).update(done=False)   # manipular el pasado no cambia nada
        self.assertEqual(self.state().xp, frozen)
        career.close_jornadas(self.player)   # idempotente
        self.assertEqual(Jornada.objects.filter(player=self.player).count(), 5)

    def test_win_streak_bonus_across_days(self):
        self.player.start_date = self.today - timedelta(days=4)
        self.player.save()
        h = self.habit(diff="dificil", days_ago=4)
        h2 = self.habit(name="Correr", a1="ritmo", diff="dificil", days_ago=4)
        for n in range(1, 5):
            for x in (h, h2):
                HabitLog.objects.create(habit=x, date=self.today - timedelta(days=n), done=True,
                                        kind="good", difficulty="dificil", attr1=x.attr1)
        st = self.state()
        self.assertEqual(st.win_streak(), 4)
        bonuses = [j.bonus for j in st.closed]
        self.assertEqual([round(b, 2) for b in bonuses], [0.0, 0.03, 0.06])

    def test_archive_takes_effect_tomorrow(self):
        a = self.habit("A", a1="ritmo")
        b = self.habit("B", a1="tiro")
        self.mark(a, "si")
        before = self.state()
        self.assertAlmostEqual(before.today_result.performance, 0.5)
        self.client.post(reverse("habit_archive", args=[b.pk]))
        self.assertAlmostEqual(self.state().today_result.performance, 0.5)
        h = Habit.objects.get(pk=b.pk)
        self.assertTrue(h.is_active_on(self.today))
        self.assertFalse(h.is_active_on(self.today + timedelta(days=1)))

    def test_soft_delete_keeps_points(self):
        h = self.habit()
        self.mark(h, "si")
        xp = self.state().xp
        self.client.post(reverse("habit_delete", args=[h.pk]))
        self.assertTrue(Habit.objects.filter(pk=h.pk, deleted_at__isnull=False).exists())
        self.assertEqual(self.state().xp, xp)
        self.assertNotContains(self.client.get(reverse("dashboard")), 'id="habit-%d"' % h.pk)
        self.assertEqual(self.mark(h, "si").status_code, 404)

    def test_bad_habit_fall_lowers_and_no_cai_raises_mentalidad(self):
        h = self.habit("Redes", kind="bad", a1="tiro")
        self.mark(h, "no")
        self.assertGreater(self.state().values["mentalidad"], 50)
        self.mark(h, "si")
        st = self.state()
        self.assertLess(st.values["tiro"], 50)
        self.assertEqual(st.values["mentalidad"], 50)

    def test_rules_locked_after_creation_day(self):
        h = self.habit(days_ago=3)
        self.client.post(reverse("habit_edit", args=[h.pk]), {
            "name": "Nuevo nombre", "description": "", "kind": "bad", "attr1": "tiro", "attr2": "",
            "difficulty": "dificil", "icon": "🎯", "color": "azul"})
        h.refresh_from_db()
        self.assertEqual((h.name, h.kind, h.attr1, h.difficulty), ("Nuevo nombre", "good", "fisico", "media"))

    def test_legacy_habit_can_be_configured_once(self):
        h = self.habit(days_ago=3)
        Habit.objects.filter(pk=h.pk).update(rules_confirmed=False)
        self.client.post(reverse("habit_edit", args=[h.pk]), {
            "name": "Gym", "description": "", "kind": "good", "attr1": "ritmo", "attr2": "fisico",
            "difficulty": "dificil", "icon": "🎯", "color": "azul"})
        h.refresh_from_db()
        self.assertEqual((h.attr1, h.attr2, h.difficulty, h.rules_confirmed), ("ritmo", "fisico", "dificil", True))
        self.assertTrue(h.rules_locked())

    def test_log_snapshot_protects_past(self):
        h = self.habit(diff="facil")
        self.mark(h, "si")
        xp = self.state().xp
        Habit.objects.filter(pk=h.pk).update(difficulty="dificil", attr1="tiro")
        self.assertEqual(self.state().xp, xp)

    def test_max_active_habits(self):
        for i in range(12):
            self.habit(f"H{i}")
        r = self.client.get(reverse("habit_create"))
        self.assertRedirects(r, reverse("dashboard"))

    def test_badges_and_profile(self):
        self.mark(self.habit(), "si")
        r = self.client.get(reverse("player_profile"))
        self.assertContains(r, "Insignias")
        self.assertContains(r, "Perfil de atributos")


class RankingTests(CareerBase):
    def test_ranking_is_opt_in_and_needs_min_days(self):
        self.player.start_date = self.today - timedelta(days=5)
        self.player.save()
        h = self.habit(days_ago=5)
        for n in range(1, 6):
            HabitLog.objects.create(habit=h, date=self.today - timedelta(days=n), done=True, kind="good",
                                    difficulty="media", attr1="fisico")
        self.assertEqual(career.ranking(), [])
        self.client.post(reverse("ranking_toggle"))
        rows = career.ranking()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["form"], 100)
        self.assertContains(self.client.get(reverse("ranking")), "J. Cardona")


# ----------------------------------------------------------------------------
# Vistas y cuentas
# ----------------------------------------------------------------------------
class ViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("jose", password="clave-segura-123", first_name="Jose")
        self.other = User.objects.create_user("otro", password="clave-segura-123")
        self.client.login(username="jose", password="clave-segura-123")
        self.today = timezone.localdate()

    def make_player(self, user=None):
        return Player.objects.create(user=user or self.user, name="Jose C", number=10, position="MED")

    def test_login_required(self):
        self.client.logout()
        r = self.client.get(reverse("dashboard"))
        self.assertEqual(r.status_code, 302)
        self.assertIn(reverse("login"), r["Location"])

    def test_public_pages(self):
        self.client.logout()
        self.assertContains(self.client.get(reverse("login")), "De vuelta a la cancha")
        self.assertContains(self.client.get(reverse("signup")), "Ficha por Rutigol")
        self.assertContains(self.client.get(reverse("reglamento")), "Reglamento de Rutigol")
        self.assertEqual(self.client.get(reverse("health")).content, b"ok")

    def test_signup_then_player_creation(self):
        self.client.logout()
        r = self.client.post(reverse("signup"), {"first_name": "Laura", "username": "laura",
                                                 "password1": "Habitos-2026-xyz", "password2": "Habitos-2026-xyz"})
        self.assertRedirects(r, reverse("player_create"))
        self.assertRedirects(self.client.get(reverse("dashboard")), reverse("player_create"))
        r = self.client.post(reverse("player_create"), {
            "name": "L. Gómez", "number": 9, "position": "DEL", "country": "CO", "foot": "izquierdo",
            "kit_primary": "#dc2626", "kit_secondary": "#ffffff", "kit_style": "rayas"})
        self.assertRedirects(r, reverse("dashboard"))
        p = Player.objects.get(user__username="laura")
        self.assertEqual((p.position, p.number, p.start_date), ("DEL", 9, self.today))
        page = self.client.get(reverse("dashboard"))
        self.assertContains(page, "Jornada de hoy")
        self.assertContains(page, "L. Gómez")

    def test_player_form_validation(self):
        r = self.client.post(reverse("player_create"), {
            "name": "X", "number": 120, "position": "DEL", "country": "", "foot": "derecho",
            "kit_primary": "#dc2626", "kit_secondary": "#dc2626", "kit_style": "lisa"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Player.objects.filter(user=self.user).exists())
        self.assertContains(r, "distinto al principal")

    def test_ajax_without_player_is_rejected(self):
        h = Habit.objects.create(user=self.user, name="Agua")
        r = self.client.post(reverse("habit_log", args=[h.pk]), {"value": "si"}, HTTP_X_REQUESTED_WITH="fetch")
        self.assertEqual(r.status_code, 409)

    def test_isolation(self):
        self.make_player()
        self.make_player(self.other)
        theirs = Habit.objects.create(user=self.other, name="Secreto del otro")
        Habit.objects.create(user=self.user, name="Mío")
        r = self.client.get(reverse("dashboard"))
        self.assertContains(r, "Mío")
        self.assertNotContains(r, "Secreto del otro")
        self.assertEqual(self.client.get(reverse("habit_detail", args=[theirs.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("habit_log", args=[theirs.pk]), {"value": "si"}).status_code, 404)

    def test_create_habit_with_attributes(self):
        self.make_player()
        r = self.client.post(reverse("habit_create"), {
            "name": "Leer 20 minutos", "description": "", "kind": "good", "attr1": "mentalidad", "attr2": "regate",
            "difficulty": "facil", "icon": "📚", "color": "azul"})
        self.assertRedirects(r, reverse("dashboard"))
        h = Habit.objects.get(name="Leer 20 minutos")
        self.assertEqual((h.attr1, h.attr2, h.difficulty, h.user), ("mentalidad", "regate", "facil", self.user))

    def test_toggle_without_js_redirects(self):
        self.make_player()
        h = Habit.objects.create(user=self.user, name="Agua")
        r = self.client.post(reverse("habit_log", args=[h.pk]), {"value": "si"})
        self.assertRedirects(r, reverse("dashboard"))

    def test_detail_grid_locks_old_days(self):
        self.make_player()
        h = Habit.objects.create(user=self.user, name="Leer")
        Habit.objects.filter(pk=h.pk).update(created_at=timezone.now() - timedelta(days=40))
        r = self.client.get(reverse("habit_detail", args=[h.pk]))
        html = r.content.decode()
        self.assertEqual(html.count('class="cell cell-'), 30)
        self.assertEqual(html.count("is-locked"), 28)

    def test_cycle_yesterday_from_detail(self):
        p = self.make_player()
        p.start_date = self.today - timedelta(days=3)
        p.save()
        h = Habit.objects.create(user=self.user, name="Meditar", kind="bad")
        Habit.objects.filter(pk=h.pk).update(created_at=timezone.now() - timedelta(days=3))
        url = reverse("habit_log", args=[h.pk])
        y = (self.today - timedelta(days=1)).isoformat()
        states = [self.client.post(url, {"value": "ciclo", "date": y, "ctx": "detail"}, HTTP_X_REQUESTED_WITH="fetch").json()["state"]
                  for _ in range(3)]
        self.assertEqual(states, ["success", "fail", "empty"])

    def test_archive_restore(self):
        self.make_player()
        h = Habit.objects.create(user=self.user, name="Viejo")
        self.client.post(reverse("habit_archive", args=[h.pk]))
        self.assertContains(self.client.get(reverse("archived")), "Viejo")
        self.assertNotContains(self.client.get(reverse("dashboard")), 'id="habit-%d"' % h.pk)
        self.client.post(reverse("habit_archive", args=[h.pk]))
        h.refresh_from_db()
        self.assertFalse(h.archived)
        self.assertIsNone(h.archived_at)

    def test_unique_log_per_day(self):
        h = Habit.objects.create(user=self.user, name="Agua")
        HabitLog.objects.create(habit=h, date=TODAY, done=True)
        with self.assertRaises(IntegrityError), transaction.atomic():
            HabitLog.objects.create(habit=h, date=TODAY, done=False)

    def test_habit_data_for_bad_habit(self):
        h = Habit.objects.create(user=self.user, name="Celular", kind=Habit.BAD)
        HabitLog.objects.create(habit=h, date=d(0), done=False)
        HabitLog.objects.create(habit=h, date=d(1), done=False)
        HabitLog.objects.create(habit=h, date=d(2), done=True)
        data = habit_data(h, TODAY)
        self.assertEqual((data["today_state"], data["current_streak"], data["rate30"]), ("success", 2, 67))
