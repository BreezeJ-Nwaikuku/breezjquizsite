from django.contrib import admin, messages
from django.utils import timezone

from .models import Quiz, Question, Choice, Assignment, WaitingRoomEntry


class ChoiceInline(admin.TabularInline):
    model = Choice
    extra = 2


class QuestionInline(admin.StackedInline):
    model = Question
    extra = 0
    show_change_link = True


@admin.register(Quiz)
class QuizAdmin(admin.ModelAdmin):
    list_display = ("title", "owner", "status", "quiz_started_at",
                    "availability_start", "availability_end", "created_at")
    list_filter = ("status", "owner")
    search_fields = ("title",)
    inlines = [QuestionInline]
    readonly_fields = ("quiz_started_at", "published_at", "created_at", "updated_at")
    actions = ["start_selected_quizzes"]

    @admin.action(description="Start selected quizzes now")
    def start_selected_quizzes(self, request, queryset):
        started = 0
        skipped = 0
        for quiz in queryset:
            if quiz.status != Quiz.Status.PUBLISHED:
                skipped += 1
                continue
            if quiz.quiz_started_at is None:
                quiz.quiz_started_at = timezone.now()
                quiz.save(update_fields=["quiz_started_at"])
                started += 1
            else:
                skipped += 1
        self.message_user(
            request,
            f"Started {started} quiz(es); skipped {skipped} (already started or not published).",
            level=messages.INFO,
        )


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ("text", "quiz", "order", "points")
    list_filter = ("quiz",)
    inlines = [ChoiceInline]


@admin.register(Assignment)
class AssignmentAdmin(admin.ModelAdmin):
    list_display = ("quiz", "classroom", "student", "created_at")


@admin.register(WaitingRoomEntry)
class WaitingRoomEntryAdmin(admin.ModelAdmin):
    list_display = ("student", "quiz", "joined_at", "left_at")
    list_filter = ("quiz", "left_at")
    search_fields = ("student__reg_number",)