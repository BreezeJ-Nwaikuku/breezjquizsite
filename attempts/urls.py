from django.urls import path
from attempts.views import quiz_violations

from . import views

app_name = "attempts"

urlpatterns = [
    path("waiting/<uuid:quiz_id>/", views.waiting_room, name="waiting_room"),
    path("waiting/<uuid:quiz_id>/status.json", views.waiting_room_status, name="waiting_room_status"),
    path("waiting/<uuid:quiz_id>/leave/", views.waiting_room_leave, name="waiting_room_leave"),
    path("take/<uuid:quiz_id>/", views.take_attempt, name="take"),
    path("take/<uuid:quiz_id>/answer/", views.post_answer, name="answer"),
    path("take/<uuid:quiz_id>/end/", views.end_attempt, name="end"),
    path("<uuid:quiz_id>/violation/", views.log_violation, name="log_violation"),
path("<uuid:quiz_id>/violations/", views.quiz_violations_json, name="violations_json"),
]