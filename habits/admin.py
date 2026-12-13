from django.contrib import admin

from .models import Habit, HabitLog


@admin.register(Habit)
class HabitAdmin(admin.ModelAdmin):
    list_display = ("name", "user", "kind", "archived", "created_at")
    list_filter = ("kind", "archived")
    search_fields = ("name", "user__username")


@admin.register(HabitLog)
class HabitLogAdmin(admin.ModelAdmin):
    list_display = ("habit", "date", "done")
    list_filter = ("done",)
    date_hierarchy = "date"
