from django.urls import path
from . import import_views

from . import views

app_name = "quizzes"

urlpatterns = [
    path("", views.quiz_list, name="list"),
    path("new/", views.quiz_create, name="create"),
    path("<uuid:pk>/edit/", views.quiz_edit, name="edit"),
    path("<uuid:pk>/publish/", views.quiz_publish, name="publish"),
    path("<uuid:pk>/unpublish/", views.quiz_unpublish, name="unpublish"),
    path("<uuid:pk>/archive/", views.quiz_archive, name="archive"),
    path("<uuid:pk>/assign/", views.quiz_assign, name="assign"),
    path("<uuid:pk>/start/", views.start_quiz, name="start"),
    path("<uuid:pk>/waiting-room-admin/", views.waiting_room_admin, name="waiting_room_admin"),
    path("bank/", views.bank_list, name="bank_list"),
    path("bank/new/", views.bank_create, name="bank_create"),
path("bank/<int:pk>/edit/", views.bank_edit, name="bank_edit"),
path("bank/<int:pk>/delete/", views.bank_delete, name="bank_delete"),
path("<uuid:quiz_pk>/questions/<int:question_pk>/save-to-bank/", views.bank_save_from_question, name="bank_save_from_question"),
    path("<uuid:quiz_pk>/questions/new/", views.question_create, name="question_create"),
    path("<uuid:quiz_pk>/questions/<int:question_pk>/edit/", views.question_edit, name="question_edit"),
    path("<uuid:quiz_pk>/assign/<uuid:assignment_pk>/remove/", views.quiz_unassign, name="unassign"),

    path("<uuid:pk>/delete/", views.quiz_delete, name="delete"),
    path("<uuid:pk>/restore/", views.quiz_restore, name="restore"),
    path("trash/", views.quiz_trash, name="trash"),
    path("<uuid:quiz_pk>/questions/<int:question_pk>/delete/", views.question_delete, name="question_delete"),
    path("<uuid:pk>/analytics/", views.quiz_analytics, name="analytics"),

    path("bank/picker.json", views.bank_picker_json, name="bank_picker_json"),
    path("<uuid:pk>/add-from-bank/", views.bank_add_to_quiz, name="bank_add_to_quiz"),
    path("<uuid:pk>/bulk-add-from-bank/", views.quiz_bulk_add_from_bank, name="bulk_add_from_bank"),
    # path("<uuid:quiz_pk>/add-random-bank/", views.add_random_from_bank, name="add_random_from_bank"),
    path("<uuid:quiz_pk>/import-questions/", import_views.import_questions_view, name="import_questions"),
    path("bulk-action/", views.quiz_bulk_action, name="bulk_action"),

]