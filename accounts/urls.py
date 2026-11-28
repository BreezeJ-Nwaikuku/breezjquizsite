from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("login/", views.TeacherAdminLoginView.as_view(), name="login"),
    path("login/student/", views.student_login, name="student_login"),
    path("join/<uuid:token>/", views.token_login, name="token_login"),
    path("logout/", views.LogoutView.as_view(), name="logout"),
    path(
        "password/",
        auth_views.PasswordChangeView.as_view(
            template_name="accounts/password_change.html",
            success_url="/accounts/password/done/",
        ),
        name="password_change",
    ),
    path(
        "password/done/",
        auth_views.PasswordChangeDoneView.as_view(
            template_name="accounts/password_change_done.html",
        ),
        name="password_change_done",
    ),
    path("whoami/", views.whoami, name="whoami"),

    path("import-csv/", views.import_users_csv, name="import_users_csv"),
    path("bulk-import/", views.bulk_import_students, name="bulk_import"),
]