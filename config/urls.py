from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

admin.site.site_header = "Quiz Platform Administration"
admin.site.site_title = "Quiz Platform Admin"
admin.site.index_title = "Administration"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls", namespace="accounts")),
    path("quizzes/", include("quizzes.urls", namespace="quizzes")),
    path("attempts/", include("attempts.urls", namespace="attempts")),
    path("", include("reports.urls", namespace="reports")),
    path("audit/", include("audit.urls", namespace="audit")),
    path("notifications/", include("notifications.urls", namespace="notifications")),
]