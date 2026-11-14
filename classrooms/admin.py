from django.contrib import admin
from .models import Classroom, ClassMembership


class MembershipInline(admin.TabularInline):
    model = ClassMembership
    extra = 1
    autocomplete_fields = ("student",)


@admin.register(Classroom)
class ClassroomAdmin(admin.ModelAdmin):
    list_display = ("name", "teacher", "is_active", "created_at")
    list_filter = ("is_active", "teacher")
    search_fields = ("name", "teacher__username", "teacher__first_name", "teacher__last_name")
    autocomplete_fields = ("teacher",)
    inlines = [MembershipInline]