from django.contrib import admin, messages
from django.utils import timezone
from django.urls import reverse
from django.utils.html import format_html

from .models import (
    Quiz, Question, Choice, Assignment, WaitingRoomEntry,
    BankQuestion, BankChoice,
)


# ============================================================
# Existing admin registrations
# ============================================================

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


# ============================================================
# Question bank admin
# ============================================================

class BankChoiceInline(admin.TabularInline):
    model = BankChoice
    extra = 2
    fields = ("text", "is_correct", "order")
    min_num = 2
    validate_min = True


@admin.register(BankQuestion)
class BankQuestionAdmin(admin.ModelAdmin):
    list_display = (
        "text_short", "owner", "points", "tags", "is_active",
        "choices_count", "updated_at",
    )
    list_filter = ("is_active", "owner")
    search_fields = ("text", "tags", "explanation")
    inlines = [BankChoiceInline]
    readonly_fields = ("created_at", "updated_at")
    list_per_page = 50
    actions = ["deactivate_questions", "reactivate_questions"]

    fieldsets = (
        ("Question", {
            "fields": ("owner", "text", "explanation", "points", "tags", "is_active"),
        }),
        ("Timestamps", {
            "fields": ("created_at", "updated_at"),
            "classes": ("collapse",),
        }),
    )

    @admin.display(description="Question", ordering="text")
    def text_short(self, obj):
        return obj.text[:80]

    @admin.display(description="Choices")
    def choices_count(self, obj):
        return obj.choices.count()

    @admin.action(description="Deactivate selected bank questions")
    def deactivate_questions(self, request, queryset):
        n = queryset.update(is_active=False)
        self.message_user(request, f"{n} question(s) deactivated.", level=messages.WARNING)

    @admin.action(description="Reactivate selected bank questions")
    def reactivate_questions(self, request, queryset):
        n = queryset.update(is_active=True)
        self.message_user(request, f"{n} question(s) reactivated.", level=messages.SUCCESS)


@admin.register(BankChoice)
class BankChoiceAdmin(admin.ModelAdmin):
    list_display = ("text", "bank_question", "is_correct", "order")
    list_filter = ("is_correct",)
    search_fields = ("text",)