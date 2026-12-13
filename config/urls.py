from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

from habits import views as habit_views
from habits.forms import LoginForm

urlpatterns = [
    path("admin/", admin.site.urls),
    path(
        "cuenta/ingresar/",
        auth_views.LoginView.as_view(authentication_form=LoginForm, redirect_authenticated_user=True),
        name="login",
    ),
    path("cuenta/salir/", auth_views.LogoutView.as_view(), name="logout"),
    path("cuenta/registro/", habit_views.signup, name="signup"),
    path("", include("habits.urls")),
]
