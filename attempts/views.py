from django.shortcuts import render

# Create your views here.
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import Attempt, AttemptQuestion
from .services import build_attempt, submit_answer, finalize_attempt, start_current_question, current_question
from quizzes.models import Quiz, WaitingRoomEntry


# ---------- Waiting room (student-facing) ----------

@login_required
def waiting_room(request, quiz_id):
    quiz = get_object_or_404(Quiz, id=quiz_id)
    if not request.user.is_student:
        return redirect("reports:dashboard")
    if quiz.quiz_started_at is not None:
        return redirect("attempts:take", quiz_id=quiz.id)
    WaitingRoomEntry.objects.get_or_create(
        quiz=quiz, student=request.user, left_at__isnull=True,
    )
    return render(request, "quizzes/waiting_room.html", {"quiz": quiz})


from .ratelimit import rate_limit

@rate_limit("waiting_status", max_requests=60, window_seconds=60, retry_after=60)
@login_required
def waiting_room_status(request, quiz_id):
    quiz = get_object_or_404(Quiz, id=quiz_id)
    user = request.user
    is_owner = user.is_admin or quiz.owner_id == user.id
    if not (request.user.is_student or is_owner):
        return JsonResponse({"error": "forbidden"}, status=403)
    entries = (
        WaitingRoomEntry.objects
        .filter(quiz=quiz, left_at__isnull=True, student__is_active=True)
        .select_related("student")
        .order_by("joined_at")
    )
    reg_numbers = [e.student.reg_number for e in entries if e.student.reg_number]
    return JsonResponse({
        "started": quiz.quiz_started_at is not None,
        "reg_numbers": reg_numbers,
        "count": len(reg_numbers),
        "server_time": timezone.now().isoformat(),
        "take_url": reverse("attempts:take", kwargs={"quiz_id": quiz.id}) if quiz.quiz_started_at else None,
    })


@login_required
@require_POST
def waiting_room_leave(request, quiz_id):
    quiz = get_object_or_404(Quiz, id=quiz_id)
    WaitingRoomEntry.objects.filter(
        quiz=quiz, student=request.user, left_at__isnull=True,
    ).update(left_at=timezone.now())
    return JsonResponse({"ok": True})


# ---------- Attempt ----------

@login_required
def take_attempt(request, quiz_id):
    quiz = get_object_or_404(Quiz, id=quiz_id)
    if not request.user.is_student:
        raise PermissionDenied
    IntegrityPolicy.objects.get_or_create(quiz=quiz)
    if quiz.quiz_started_at is None:
        # Not started — send to waiting room.
        return redirect("attempts:waiting_room", quiz_id=quiz.id)

    try:
        attempt = build_attempt(request.user, quiz, request=request)
    except PermissionError as e:
        messages.error(request, str(e))
        return redirect("reports:dashboard")

    # If leaving the waiting room to take the quiz, close the waiting entry.
    WaitingRoomEntry.objects.filter(
        quiz=quiz, student=request.user, left_at__isnull=True,
    ).update(left_at=timezone.now())

    if attempt.status != Attempt.Status.IN_PROGRESS:
        return redirect("reports:result", attempt_id=attempt.id)

    aq = current_question(attempt)
    if aq is None:
        finalize_attempt(attempt)
        return redirect("reports:result", attempt_id=attempt.id)

    start_current_question(aq, quiz)

    # Check for recovery opportunity (disconnect grace period)
    from .services import check_and_recover
    recovery_state, new_deadline = check_and_recover(attempt, aq)

    if recovery_state == "expired":
        # Deadline passed beyond grace — record as unanswered and advance
        submit_answer(request.user, attempt.id, aq.id, None)
        return redirect("attempts:take", quiz_id=quiz.id)

    # If "recovered", the deadline was extended server-side
    # If "ok", normal flow
    now = timezone.now()
    remaining = max(0, int((aq.deadline - now).total_seconds()))

    context = {
        "attempt": attempt,
        "aq": aq,
        "remaining": remaining,
        "total": attempt.questions.count(),
        "answered": attempt.questions.filter(answered_at__isnull=False).count(),
        "choices": aq.question.choices.filter(id__in=aq.choice_order),
    }

    if recovery_state == "recovered":
        context["recovered"] = True
        context["recovered_seconds"] = int(remaining)
        messages.info(
            request,
            f"Welcome back — your time on this question was extended "
            f"because your connection dropped. You have {int(remaining)} seconds remaining.",
        )

    return render(request, "quizzes/take.html", context)



@login_required
@require_POST
def post_answer(request, quiz_id):
    quiz = get_object_or_404(Quiz, id=quiz_id)
    try:
        attempt = Attempt.objects.get(quiz=quiz, student=request.user, status=Attempt.Status.IN_PROGRESS)
    except Attempt.DoesNotExist:
        return redirect("attempts:waiting_room", quiz_id=quiz.id)

    aq_id = request.POST.get("attempt_question_id")
    choice_id = request.POST.get("choice_id")
    if not aq_id:
        raise PermissionDenied
    attempt, next_aq = submit_answer(
        request.user, attempt.id, int(aq_id), int(choice_id) if choice_id else None,
    )
    if next_aq is None:
        finalize_attempt(attempt)
        return redirect("reports:result", attempt_id=attempt.id)
    return redirect("attempts:take", quiz_id=quiz.id)


@login_required
@require_POST
def end_attempt(request, quiz_id):
    attempt = get_object_or_404(Attempt, quiz_id=quiz_id, student=request.user, status=Attempt.Status.IN_PROGRESS)
    finalize_attempt(attempt)
    return redirect("reports:result", attempt_id=attempt.id)




# ---------- Integrity monitoring ----------

from .models import Violation, IntegrityPolicy
from django.views.decorators.csrf import csrf_exempt
from django.db.models import Count, Q


def _get_policy(quiz):
    """Return the quiz's policy, creating a default one if missing."""
    policy, _ = IntegrityPolicy.objects.get_or_create(quiz=quiz)
    return policy


@login_required
@require_POST
def log_violation(request, quiz_id):
    """
    Client-side event reporter. Accepts a single JSON body: {"type": "tab_switch"}.
    The attempt is looked up by (request.user, quiz, status=in_progress) — so the
    student cannot forge another reg number: they can only report on their own
    active attempt.
    """
    quiz = get_object_or_404(Quiz, id=quiz_id)
    if not request.user.is_student:
        return JsonResponse({"error": "forbidden"}, status=403)

    try:
        attempt = Attempt.objects.get(
            quiz=quiz, student=request.user, status=Attempt.Status.IN_PROGRESS,
        )
    except Attempt.DoesNotExist:
        return JsonResponse({"error": "no_active_attempt"}, status=404)

    # Accept both form-encoded and JSON
    vtype = request.POST.get("type")
    if not vtype and request.content_type == "application/json":
        import json
        try:
            vtype = (json.loads(request.body) or {}).get("type")
        except (ValueError, TypeError):
            vtype = None

    if vtype not in dict(Violation.Type.choices):
        return JsonResponse({"error": "invalid_type"}, status=400)

    Violation.objects.create(
        attempt=attempt,
        violation_type=vtype,
        user_agent=(request.META.get("HTTP_USER_AGENT") or "")[:255],
        detail=(request.POST.get("detail") or "")[:255],
    )

    policy = _get_policy(quiz)
    tab_switch_count = attempt.violations.filter(violation_type=Violation.Type.TAB_SWITCH).count()

    auto_submitted = False
    if policy.auto_submit_after and tab_switch_count >= policy.auto_submit_after:
        from .services import finalize_attempt
        finalize_attempt(attempt)
        auto_submitted = True

    return JsonResponse({
        "ok": True,
        "tab_switch_count": tab_switch_count,
        "auto_submitted": auto_submitted,
        "redirect": reverse("reports:result", kwargs={"attempt_id": attempt.id}) if auto_submitted else None,
    })


def _teacher_can_view(request, quiz):
    return request.user.is_admin or quiz.owner_id == request.user.id


@login_required
def quiz_violations(request, quiz_id):
    """Live teacher monitor: shows every violation for this quiz, grouped by student."""
    quiz = get_object_or_404(Quiz, id=quiz_id)
    if not _teacher_can_view(request, quiz):
        raise PermissionDenied

    attempts = (
        Attempt.objects.filter(quiz=quiz)
        .select_related("student")
        .prefetch_related("violations")
        .order_by("-started_at")
    )

    rows = []
    for a in attempts:
        violations = list(a.violations.all())
        counts = {}
        for v in violations:
            counts[v.violation_type] = counts.get(v.violation_type, 0) + 1
        rows.append({
            "attempt": a,
            "reg": a.student.reg_number or a.student.username,
            "status": a.get_status_display(),
            "score": a.score,
            "max": a.max_score,
            "started_at": a.started_at,
            "finished_at": a.finished_at,
            "tab_switch": counts.get(Violation.Type.TAB_SWITCH, 0),
            "window_blur": counts.get(Violation.Type.WINDOW_BLUR, 0),
            "fullscreen_exit": counts.get(Violation.Type.FULLSCREEN_EXIT, 0),
            "copy": counts.get(Violation.Type.COPY, 0) + counts.get(Violation.Type.PASTE, 0),
            "right_click": counts.get(Violation.Type.CONTEXT_MENU, 0),
            "total": len(violations),
            "recent": violations[:5],
        })

    rows.sort(key=lambda r: (-r["tab_switch"], -r["total"]))
    return render(request, "teacher/quiz_violations.html", {
        "quiz": quiz,
        "rows": rows,
        "total_violations": sum(r["total"] for r in rows),
    })


@login_required
def quiz_violations_json(request, quiz_id):
    """Polling endpoint for the teacher monitor (auto-refresh without reload)."""
    quiz = get_object_or_404(Quiz, id=quiz_id)
    if not _teacher_can_view(request, quiz):
        return JsonResponse({"error": "forbidden"}, status=403)

    attempts = Attempt.objects.filter(quiz=quiz).select_related("student").prefetch_related("violations")
    data = []
    for a in attempts:
        counts = (
            a.violations.values("violation_type")
            .annotate(n=Count("id"))
        )
        cmap = {c["violation_type"]: c["n"] for c in counts}
        data.append({
            "attempt_id": str(a.id),
            "reg": a.student.reg_number or a.student.username,
            "status": a.status,
            "tab_switch": cmap.get("tab_switch", 0),
            "window_blur": cmap.get("window_blur", 0),
            "fullscreen_exit": cmap.get("fullscreen_exit", 0),
            "copy": cmap.get("copy", 0) + cmap.get("paste", 0),
            "right_click": cmap.get("context_menu", 0),
            "total": sum(cmap.values()),
        })
    data.sort(key=lambda r: (-r["tab_switch"], -r["total"]))
    return JsonResponse({"attempts": data})