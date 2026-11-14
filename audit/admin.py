"""
Django admin for the audit log.

Design:
  - Read-only — no add, no edit, no delete via admin.
  - Filters on every dimension: action, actor, target_type, date.
  - Custom CSV export action.
  - Metadata rendered as pretty JSON inline (not raw).
"""

import csv
from datetime import datetime

from django.contrib import admin, messages
from django.http import HttpResponse
from django.utils.html import format_html
from django.urls import reverse

from .models import AuditLog, AuditAction


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = (
        "created_at_display", "action_display", "actor_display",
        "target_link", "ip_address",
    )
    list_filter = (
        "action",
        "target_type",
        ("actor", admin.RelatedOnlyFieldListFilter),
        ("created_at", admin.DateFieldListFilter),
    )
    search_fields = (
        "target_repr",
        "actor__username",
        "actor__reg_number",
        "target_id",
        "ip_address",
        "metadata",
    )
    date_hierarchy = "created_at"
    ordering = ("-created_at",)
    list_per_page = 100
    show_full_result_count = False  # expensive on large tables
    actions = ["export_as_csv"]

    # ---- Read-only: no add, no edit, no delete via admin ----
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        # Admins can bulk-delete via the purge management command
        # (audit_purge). Admin doesn't allow it.
        return False

    # ---- Custom display columns ----

    @admin.display(description="When", ordering="-created_at")
    def created_at_display(self, obj):
        return obj.created_at.strftime("%Y-%m-%d %H:%M:%S")

    @admin.display(description="Action", ordering="action")
    def action_display(self, obj):
        color = {
            "auth.login.success": "#16a34a",
            "auth.login.failed": "#dc2626",
            "quiz.published": "#2563eb",
            "quiz.unpublished": "#ea580c",
            "quiz.deleted": "#991b1b",
            "question.deleted": "#991b1b",
            "attempt.completed": "#0891b2",
        }.get(obj.action, "#64748b")

        return format_html(
            '<span style="display:inline-block;padding:2px 8px;'
            'border-radius:4px;background:{};color:#fff;'
            'font-size:11px;font-family:monospace;">{}</span>',
            color, obj.action,
        )

    @admin.display(description="Actor", ordering="actor")
    def actor_display(self, obj):
        if not obj.actor:
            return "— system —"
        label = obj.actor.reg_number or obj.actor.username
        role = getattr(obj.actor, "role", "")
        return f"{label} ({role})"

    @admin.display(description="Target")
    def target_link(self, obj):
        return format_html(
            '<span style="font-family:monospace;font-size:11px;">{}:{}</span><br>'
            '<span style="font-size:12px;">{}</span>',
            obj.target_type, obj.target_id, obj.target_repr or "",
        )

    # ---- Bulk CSV export action ----

    @admin.action(description="Export selected entries to CSV")
    def export_as_csv(self, request, queryset):
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = (
            f'attachment; filename="audit-export-{datetime.now():%Y%m%d-%H%M%S}.csv"'
        )
        writer = csv.writer(response)
        writer.writerow([
            "created_at", "action", "actor", "actor_role",
            "target_type", "target_id", "target_repr",
            "ip_address", "metadata_json",
        ])
        for entry in queryset.select_related("actor"):
            actor_label = ""
            actor_role = ""
            if entry.actor:
                actor_label = entry.actor.reg_number or entry.actor.username
                actor_role = entry.actor.role
            writer.writerow([
                entry.created_at.isoformat(),
                entry.action,
                actor_label,
                actor_role,
                entry.target_type,
                entry.target_id,
                entry.target_repr,
                entry.ip_address or "",
                str(entry.metadata),
            ])

        self.message_user(
            request,
            f"Exported {queryset.count()} audit entries to CSV.",
            level=messages.SUCCESS,
        )
        return response