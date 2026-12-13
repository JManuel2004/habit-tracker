from django.db import migrations


def forwards(apps, schema_editor):
    Habit = apps.get_model("habits", "Habit")
    HabitLog = apps.get_model("habits", "HabitLog")
    # Los hábitos existentes reciben una configuración inicial editable una vez.
    Habit.objects.all().update(rules_confirmed=False)
    for habit in Habit.objects.filter(archived=True, archived_at__isnull=True):
        habit.archived_at = habit.updated_at
        habit.save(update_fields=["archived_at"])
    for habit in Habit.objects.all():
        HabitLog.objects.filter(habit=habit, kind="").update(
            kind=habit.kind, difficulty=habit.difficulty, attr1=habit.attr1, attr2=habit.attr2)


class Migration(migrations.Migration):
    dependencies = [("habits", "0002_modo_jugador")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
