from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .models import Notification


@login_required
def notifications_list(request):
    """Full notifications page with pagination."""
    qs = Notification.objects.filter(recipient=request.user).order_by("-created_at")
    paginator = Paginator(qs, 50)
    page = paginator.get_page(request.GET.get("page"))
    return render(request, "notifications/list.html", {"page": page})


@login_required
def unread_count(request):
    qs = Notification.objects.filter(recipient=request.user, read_at__isnull=True)
    count = qs.count()
    recent = list(
        qs.order_by("-created_at").values("id", "verb", "url")[:3]
    )
    return JsonResponse({
        "count": count,
        "new_notifications": recent,
    })


@login_required
def unread_list(request):
    """JSON: the 10 most recent notifications. Fetched when bell is clicked."""
    qs = Notification.objects.filter(
        recipient=request.user,
    ).order_by("-created_at")[:10]

    return JsonResponse({
        "notifications": [
            {
                "id": n.pk,
                "verb": n.verb,
                "url": n.url,
                "is_read": n.is_read,
                "created_at": n.created_at.isoformat(),
                "created_at_display": n.created_at.strftime("%b %d, %H:%M"),
            }
            for n in qs
        ]
    })


@login_required
@require_POST
def mark_read(request, pk):
    """Mark one notification as read. Returns JSON."""
    n = get_object_or_404(Notification, pk=pk, recipient=request.user)
    n.mark_read()
    return JsonResponse({"ok": True})


@login_required
@require_POST
def mark_all_read(request):
    """Mark every unread notification as read."""
    from django.utils import timezone
    count = Notification.objects.filter(
        recipient=request.user, read_at__isnull=True,
    ).update(read_at=timezone.now())
    return JsonResponse({"ok": True, "count": count})


@login_required
def go(request, pk):
    """
    Mark as read and redirect to the target URL.
    Used for clicking a notification in the dropdown or on the full page.
    """
    n = get_object_or_404(Notification, pk=pk, recipient=request.user)
    n.mark_read()
    if n.url:
        return redirect(n.url)
    return redirect("notifications:list")