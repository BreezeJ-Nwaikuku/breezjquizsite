from django.urls import path
from attempts.views import quiz_violations

from . import views

app_name = "reports"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("results/<uuid:attempt_id>/", views.result, name="result"),
    path("teacher/quizzes/<uuid:pk>/results/", views.quiz_results, name="quiz_results"),
    path("teacher/quizzes/<uuid:pk>/results.csv", views.quiz_results_csv, name="quiz_results_csv"),
    path("health/", views.health, name="health"),
    path("teacher/quizzes/<uuid:quiz_id>/violations/", quiz_violations, name="quiz_violations"),
    path("teacher/quizzes/<uuid:pk>/analytics/", views.quiz_analytics, name="quiz_analytics"),
    
]