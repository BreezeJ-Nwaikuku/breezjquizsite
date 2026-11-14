from django.urls import path

from . import views

app_name = "reports"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("results/<uuid:attempt_id>/", views.result, name="result"),
    path("teacher/quizzes/<uuid:pk>/results/", views.quiz_results, name="quiz_results"),
    path("teacher/quizzes/<uuid:pk>/results.csv", views.quiz_results_csv, name="quiz_results_csv"),
    path("health/", views.health, name="health"),
]