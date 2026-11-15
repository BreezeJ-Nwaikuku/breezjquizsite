from django.contrib import admin
from .models import Notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("recipient", "verb", "created_at", "is_read")
    list_filter = ("read_at",)
    search_fields = ("recipient__username", "recipient__reg_number", "verb")
    date_hierarchy = "created_at"
    readonly_fields = ("created_at",)

    def has_add_permission(self, request):
        return False  # notifications are created programmatically