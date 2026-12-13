from django.contrib import admin

from .models import Habit, HabitLog, Jornada, Player


@admin.register(Player)
class PlayerAdmin(admin.ModelAdmin):
    list_display = ("name", "number", "position", "user", "public_ranking", "start_date")
    search_fields = ("name", "user__username")


@admin.register(Habit)
class HabitAdmin(admin.ModelAdmin):
    list_display = ("name", "user", "kind", "attr1", "attr2", "difficulty", "archived", "deleted_at", "created_at")
    list_filter = ("kind", "archived", "difficulty")
    search_fields = ("name", "user__username")


@admin.register(HabitLog)
class HabitLogAdmin(admin.ModelAdmin):
    list_display = ("habit", "date", "done", "kind", "difficulty")
    list_filter = ("done",)
    date_hierarchy = "date"


@admin.register(Jornada)
class JornadaAdmin(admin.ModelAdmin):
    list_display = ("player", "date", "result", "performance", "win_streak")
    list_filter = ("result",)
