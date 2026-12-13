from django.urls import path

from . import views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("salud/", views.health, name="health"),
    path("reglamento/", views.reglamento, name="reglamento"),
    path("jugador/", views.player_profile, name="player_profile"),
    path("jugador/crear/", views.player_create, name="player_create"),
    path("jugador/editar/", views.player_edit, name="player_edit"),
    path("ranking/", views.ranking, name="ranking"),
    path("ranking/participar/", views.ranking_toggle, name="ranking_toggle"),
    path("archivados/", views.archived, name="archived"),
    path("habitos/nuevo/", views.habit_create, name="habit_create"),
    path("habitos/<int:pk>/", views.habit_detail, name="habit_detail"),
    path("habitos/<int:pk>/editar/", views.habit_edit, name="habit_edit"),
    path("habitos/<int:pk>/marcar/", views.habit_log, name="habit_log"),
    path("habitos/<int:pk>/archivar/", views.habit_archive, name="habit_archive"),
    path("habitos/<int:pk>/eliminar/", views.habit_delete, name="habit_delete"),
]
