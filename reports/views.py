import csv

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Avg, Count
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render


from django.db.models import Count, Q, Avg, F
from attempts.models import Attempt, AttemptQuestion, Answer


from quizzes.models import Quiz, Assignment
from classrooms.models import Classroom
from attempts.models import Attempt
from attempts.services import quizzes_visible_to_student

@login_required
def dashboard(request):
    u = request.user
    if u.is_admin:
        # Superusers and admins go to the teacher dashboard by default;
        # they can reach /admin/ from the top nav.
        return _teacher_dashboard(request)
    if u.is_teacher:
        return _teacher_dashboard(request)
    return _student_dashboard(request)


def _student_dashboard(request):
    from .services import compute_student_dashboard
    from django.core.cache import cache

    cache_key = f"dashboard:student:{request.user.pk}"
    context = cache.get(cache_key)
    if context is None:
        context = compute_student_dashboard(request.user)
        cache.set(cache_key, context, timeout=60)

    # In-progress attempts are always fresh — don't cache them
    context["in_progress"] = Attempt.objects.filter(
        student=request.user, status=Attempt.Status.IN_PROGRESS,
    ).select_related("quiz").first()

    return render(request, "student/dashboard.html", context)


def _teacher_dashboard(request):
    from .services import compute_teacher_dashboard
    from django.core.cache import cache

    cache_key = f"dashboard:teacher:{request.user.pk}"
    context = cache.get(cache_key)
    if context is None:
        context = compute_teacher_dashboard(request.user)
        cache.set(cache_key, context, timeout=60)

    return render(request, "teacher/dashboard.html", context)

# def _student_dashboard(request):
#     from attempts.services import quizzes_visible_to_student
#     from .services import get_student_dashboard_stats

#     stats = get_student_dashboard_stats(request.user)

#     visible = quizzes_visible_to_student(request.user).prefetch_related("assignments")
#     in_progress = Attempt.objects.filter(
#         student=request.user, status=Attempt.Status.IN_PROGRESS,
#     ).select_related("quiz")
#     past = Attempt.objects.filter(
#         student=request.user,
#     ).exclude(status=Attempt.Status.IN_PROGRESS).select_related("quiz").order_by("-finished_at")[:20]

#     return render(request, "student/dashboard.html", {
#         "stats": stats,
#         "quizzes": visible,
#         "in_progress": in_progress,
#         "past": past,
#     })


# def _teacher_dashboard(request):
#     from .services import get_teacher_dashboard_stats

#     stats = get_teacher_dashboard_stats(request.user)

#     quizzes = Quiz.objects.filter(owner=request.user).annotate(
#         attempt_count=Count("attempts"),
#         avg_score=Avg("attempts__score"),
#     )
#     classrooms = Classroom.objects.filter(teacher=request.user)
#     recent = Attempt.objects.filter(quiz__owner=request.user).select_related(
#         "student", "quiz",
#     ).order_by("-started_at")[:20]

#     return render(request, "teacher/dashboard.html", {
#         "stats": stats,
#         "quizzes": quizzes,
#         "classrooms": classrooms,
#         "recent": recent,
#     })

from attempts.services import compute_time_analytics

@login_required
def result(request, attempt_id):
    attempt = get_object_or_404(
        Attempt.objects.select_related("quiz", "student"), pk=attempt_id,
    )
    allowed = (
        attempt.student_id == request.user.id
        or request.user.is_admin
        or attempt.quiz.owner_id == request.user.id
    )
    if not allowed:
        raise PermissionDenied

    can_reveal = (
        request.user.is_admin
        or attempt.quiz.owner_id == request.user.id
        or attempt.quiz.reveal_answers_after is None
        or (attempt.finished_at and attempt.quiz.reveal_answers_after <= attempt.finished_at)
    )

    details = []
    if can_reveal:
        for aq in attempt.questions.select_related("question").prefetch_related("question__choices", "answer__choice"):
            correct = aq.question.choices.filter(is_correct=True).first()
            try:
                chosen = aq.answer.choice
            except Exception:
                chosen = None
            details.append({"aq": aq, "correct": correct, "chosen": chosen})

    time_analytics = compute_time_analytics(attempt)

    return render(request, "quizzes/result.html", {
        "attempt": attempt, "details": details, "can_reveal": can_reveal, "time_analytics": time_analytics,
    })


@login_required
def quiz_results(request, pk):
    quiz = get_object_or_404(Quiz, pk=pk)
    if not (request.user.is_admin or quiz.owner_id == request.user.id):
        raise PermissionDenied
    qs = Attempt.objects.filter(quiz=quiz).select_related("student").order_by("-started_at")
    q = request.GET.get("q")
    if q:
        qs = qs.filter(student__reg_number__icontains=q)
    status = request.GET.get("status")
    if status:
        qs = qs.filter(status=status)
    paginator = Paginator(qs, 25)
    page = paginator.get_page(request.GET.get("page"))
    return render(request, "teacher/quiz_results.html", {
        "quiz": quiz, "page": page, "q": q or "", "status": status or "",
    })


@login_required
def quiz_results_csv(request, pk):
    quiz = get_object_or_404(Quiz, pk=pk)
    if not (request.user.is_admin or quiz.owner_id == request.user.id):
        raise PermissionDenied
    resp = HttpResponse(content_type="text/csv")
    resp["Content-Disposition"] = f'attachment; filename="quiz-{pk}-results.csv"'
    w = csv.writer(resp)
    w.writerow(["reg_number", "status", "score", "max_score", "percent", "started_at", "finished_at"])
    for a in Attempt.objects.filter(quiz=quiz).select_related("student"):
        pct = ""
        if a.max_score and a.score is not None:
            pct = round(a.score * 100 / a.max_score)
        w.writerow([
            a.student.reg_number or a.student.username,
            a.status,
            a.score if a.score is not None else "",
            a.max_score if a.max_score is not None else "",
            pct,
            a.started_at,
            a.finished_at or "",
        ])
    return resp


# ---- Health endpoint (item 4) ----

import time
import os
from django.http import JsonResponse, HttpRequest
from django.db import connection
from django.db.utils import OperationalError, DatabaseError
from django.conf import settings as _settings


_APP_START = time.time()
_APP_VERSION = "1.0.0"


def health(request: HttpRequest) -> JsonResponse:
    """
    Lightweight JSON health check for uptime monitoring.

    - GET /health/                → OK if DB responds quickly
    - GET /health/?token=<token>  → required if HEALTH_TOKEN is set
    - HEAD/GET both work

    Returns 200 with {"status": "ok"} or {"status": "degraded"}, 
    or 503 with {"status": "error"} when the DB is unreachable.
    """
    # Optional token gate (set HEALTH_TOKEN in .env to require it)
    required_token = os.environ.get("HEALTH_TOKEN", "").strip()
    if required_token:
        provided = (
            request.GET.get("token", "")
            or request.META.get("HTTP_AUTHORIZATION", "").replace("Bearer ", "", 1)
        )
        if provided != required_token:
            return JsonResponse(
                {"status": "forbidden", "detail": "invalid or missing token"},
                status=403,
            )

    payload = {
        "status": "ok",
        "db": "ok",
        "db_response_ms": None,
        "version": _APP_VERSION,
        "uptime_seconds": int(time.time() - _APP_START),
        "server_time": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }

    try:
        t0 = time.monotonic()
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        elapsed_ms = int((time.monotonic() - t0) * 1000)
        payload["db_response_ms"] = elapsed_ms

        if elapsed_ms > 1000:
            payload["status"] = "degraded"
            payload["db"] = "slow"

        return JsonResponse(payload, status=200)

    except (OperationalError, DatabaseError) as e:
        payload["status"] = "error"
        payload["db"] = "error"
        payload["error"] = f"{type(e).__name__}: {str(e)[:200]}"
        return JsonResponse(payload, status=503)

    except Exception as e:
        # Any other exception — don't leak a traceback, but report a generic error
        payload["status"] = "error"
        payload["db"] = "error"
        payload["error"] = f"{type(e).__name__}: {str(e)[:200]}"
        return JsonResponse(payload, status=503)




@login_required
def quiz_analytics(request, pk):
    quiz = get_object_or_404(Quiz, id=pk)
    
    # Security check
    if not (request.user.is_admin or quiz.owner_id == request.user.id):
        raise PermissionDenied

    # Get only completed attempts to keep analytics clean
    completed_attempts = Attempt.objects.filter(quiz=quiz, status=Attempt.Status.COMPLETED)
    total_attempts = completed_attempts.count()
    
    # Calculate stats per question
    questions_data = []
    for q in quiz.questions.all():
        # Query all attempt questions for this specific question
        aqs = AttemptQuestion.objects.filter(
            attempt__in=completed_attempts, 
            question=q
        )
        
        # Count correct vs total, and calculate average time spent
        stats = aqs.aggregate(
            total_answered=Count('id'),
            correct_count=Count('id', filter=Q(is_correct=True)),
            avg_time=Avg(F('answered_at') - F('started_at'))
        )
        
        total = stats['total_answered'] or 0
        correct = stats['correct_count'] or 0
        percentage = int((correct / total * 100)) if total > 0 else 0
        
        # Calculate average time in seconds
        avg_seconds = int(stats['avg_time'].total_seconds()) if stats['avg_time'] else 0
        
        # Build choice distribution so teachers can see popular wrong answers
        choice_distribution = []
        for choice in q.choices.all():
            choice_count = Answer.objects.filter(attempt_question__in=aqs, choice=choice).count()
            choice_pct = int((choice_count / total * 100)) if total > 0 else 0
            
            choice_distribution.append({
                'choice': choice,
                'count': choice_count,
                'percent': choice_pct,
                'is_correct': choice.is_correct
            })
            
        # Sort choices by most selected first
        choice_distribution.sort(key=lambda x: x['count'], reverse=True)
        
        questions_data.append({
            'question': q,
            'total_answered': total,
            'correct_count': correct,
            'percentage': percentage,
            'avg_seconds': avg_seconds,
            'choice_distribution': choice_distribution,
            # Flag as "needs review" if less than 40% of students got it right
            'is_troublesome': percentage < 40 and total > 0
        })

    # Sort by hardest question first
    questions_data.sort(key=lambda x: x['percentage'])

    return render(request, "teacher/quiz_analytics.html", {
        "quiz": quiz,
        "questions_data": questions_data,
        "total_completed": total_attempts,
    })