from django.contrib import admin

from .models import Attempt, AttemptQuestion, Answer, ResultSnapshot
from .models import Violation, IntegrityPolicy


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




@admin.register(Violation)
class ViolationAdmin(admin.ModelAdmin):
    list_display = ("attempt", "violation_type", "occurred_at")
    list_filter = ("violation_type", "occurred_at")
    search_fields = ("attempt__student__reg_number",)

@admin.register(IntegrityPolicy)
class IntegrityPolicyAdmin(admin.ModelAdmin):
    list_display = ("quiz", "warn_on_tab_switch", "require_fullscreen", "auto_submit_after")


admin.site.register(Answer)
admin.site.register(ResultSnapshot)