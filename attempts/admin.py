from django.contrib import admin

from .models import Attempt, AttemptQuestion, Answer, ResultSnapshot


class AttemptQuestionInline(admin.TabularInline):
    model = AttemptQuestion
    extra = 0
    fields = ("position", "question", "started_at", "deadline", "answered_at", "is_correct", "points_awarded")
    readonly_fields = ("position", "question", "started_at", "deadline", "answered_at", "is_correct", "points_awarded")
    can_delete = False


@admin.register(Attempt)
class AttemptAdmin(admin.ModelAdmin):
    list_display = ("student", "quiz", "status", "score", "max_score", "started_at", "finished_at")
    list_filter = ("status", "quiz")
    search_fields = ("student__reg_number", "student__username", "quiz__title")
    inlines = [AttemptQuestionInline]


admin.site.register(Answer)
admin.site.register(ResultSnapshot)