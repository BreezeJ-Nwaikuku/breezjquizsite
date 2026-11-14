"""
Teacher/admin-facing audit viewer.

Rules:
  - Admin (is_admin or superuser): sees everything.
  - Teacher: sees only their OWN actions + actions affecting their quizzes.
  - Student: 403.
"""

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import render

from quizzes.models import Quiz
from .models import AuditLog


@login_required
def audit_list(request):
    user = request.user

    if not (user.is_admin or user.is_teacher):
        raise PermissionDenied("Only teachers and admins can view the audit log.")

    qs = AuditLog.objects.select_related("actor").order_by("-created_at")

    # Non-admins only see logs they caused, or logs affecting their own quizzes.
    if not user.is_admin:
        own_quiz_ids = Quiz.objects.filter(owner=user).values_list("id", flat=True)
        own_quiz_ids_str = [str(pk) for pk in own_quiz_ids]
        qs = qs.filter(
            Q(actor=user) |
            Q(target_type="quizzes.Quiz", target_id__in=own_quiz_ids_str) |
            Q(target_type="quizzes.Question") &
                Q(metadata__quiz_id__in=own_quiz_ids_str)
        )

    # Filters from query string
    action_filter = request.GET.get("action", "").strip()
    if action_filter:
        qs = qs.filter(action=action_filter)

    search = request.GET.get("q", "").strip()
    if search:
        qs = qs.filter(
            Q(target_repr__icontains=search) |
            Q(actor__username__icontains=search) |
            Q(actor__reg_number__icontains=search) |
            Q(target_id__icontains=search)
        )

    paginator = Paginator(qs, 50)
    page = paginator.get_page(request.GET.get("page"))

    # Build action filter choices (only ones relevant to this user's view)
    all_actions = (
        AuditLog.objects.values_list("action", flat=True).distinct().order_by("action")
    )

    return render(request, "audit/teacher_list.html", {
        "page": page,
        "action_filter": action_filter,
        "search": search,
        "all_actions": all_actions,
        "is_admin": user.is_admin,
    })