from django.urls import path
from . import views

app_name = "notifications"

urlpatterns = [
    path("", views.notifications_list, name="list"),
    path("unread-count/", views.unread_count, name="unread_count"),
    path("unread-list/", views.unread_list, name="unread_list"),
    path("<int:pk>/mark-read/", views.mark_read, name="mark_read"),
    path("mark-all-read/", views.mark_all_read, name="mark_all_read"),
    path("<int:pk>/go/", views.go, name="go"),
]