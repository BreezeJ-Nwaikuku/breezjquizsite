"""
Dashboard statistics — one place for all dashboard computations.
"""

from datetime import timedelta

from django.core.cache import cache
from django.db.models import Avg, Count, Max, Q
from django.utils import timezone

from accounts.models import User
from classrooms.models import Classroom, ClassMembership
from quizzes.models import Quiz, Assignment
from attempts.models import Attempt, AttemptQuestion


def get_student_dashboard_stats(student, cache_seconds=0):
    """Statistics for the student dashboard cards."""
    now = timezone.now()

    # Visible quizzes (published + in window + assigned to this student)
    from attempts.services import quizzes_visible_to_student
    visible_qs = quizzes_visible_to_student(student)
    available_count = visible_qs.count()

    # In progress attempts
    in_progress_qs = Attempt.objects.filter(
        student=student, status=Attempt.Status.IN_PROGRESS,
    )
    in_progress_count = in_progress_qs.count()

    # Completed attempts this term (last 90 days — approximates a term)
    term_cutoff = now - timedelta(days=90)
    term_attempts = Attempt.objects.filter(
        student=student,
        status=Attempt.Status.COMPLETED,
        finished_at__gte=term_cutoff,
    )

    term_stats = term_attempts.aggregate(
        count=Count("id"),
        avg_score=Avg("score"),
        avg_max=Avg("max_score"),
    )

    # Calculate average percentage (guard divide-by-zero)
    term_pct = None
    if term_stats["avg_score"] is not None and term_stats["avg_max"]:
        term_pct = round((term_stats["avg_score"] / term_stats["avg_max"]) * 100)

    # Best attempt ever
    best = Attempt.objects.filter(
        student=student, status=Attempt.Status.COMPLETED,
    ).order_by("-score").select_related("quiz").first()

    best_pct = None
    if best and best.max_score:
        best_pct = round((best.score / best.max_score) * 100)

    return {
        "available_count": available_count,
        "in_progress_count": in_progress_count,
        "term_attempt_count": term_stats["count"] or 0,
        "term_avg_pct": term_pct,
        "best_pct": best_pct,
        "best_quiz_title": best.quiz.title if best else None,
    }


def get_teacher_dashboard_stats(teacher, cache_seconds=60):
    """
    Statistics for the teacher dashboard cards.

    Cached for 60 seconds by default — the aggregates are expensive and
    don't need to be live.
    """
    cache_key = f"teacher_dashboard_stats:{teacher.pk}"
    if cache_seconds:
        cached = cache.get(cache_key)
        if cached is not None:
            return cached

    now = timezone.now()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

    # Quizzes owned by this teacher
    quizzes_qs = Quiz.objects.filter(owner=teacher)
    live_quizzes = quizzes_qs.filter(
        status=Quiz.Status.PUBLISHED,
        quiz_started_at__isnull=False,
        availability_end__gt=now,
    ).count()

    # All attempts on this teacher's quizzes
    attempts_qs = Attempt.objects.filter(quiz__owner=teacher)

    # Attempts today
    attempts_today = attempts_qs.filter(started_at__gte=today_start).count()

    # Currently in-progress
    in_progress_count = attempts_qs.filter(
        status=Attempt.Status.IN_PROGRESS,
    ).count()

    # Completed today
    completed_today = attempts_qs.filter(
        status=Attempt.Status.COMPLETED,
        finished_at__gte=today_start,
    ).count()

    # Struggling students — those with completed attempts averaging < 50%
    # We do this in Python to avoid a complex aggregate query
    # (only over this teacher's quizzes)
    struggling_qs = (
        Attempt.objects.filter(
            quiz__owner=teacher,
            status=Attempt.Status.COMPLETED,
        )
        .values("student__id", "student__reg_number", "student__username")
        .annotate(
            total_score=Avg("score"),
            total_max=Avg("max_score"),
        )
    )
    struggling = []
    for row in struggling_qs:
        if row["total_max"] and row["total_max"] > 0:
            pct = (row["total_score"] / row["total_max"]) * 100
            if pct < 50:
                struggling.append({
                    "id": row["student__id"],
                    "reg_number": row["student__reg_number"],
                    "username": row["student__username"],
                    "avg_pct": round(pct),
                })
    struggling.sort(key=lambda s: s["avg_pct"])

    result = {
        "live_quizzes": live_quizzes,
        "attempts_today": attempts_today,
        "in_progress_count": in_progress_count,
        "completed_today": completed_today,
        "struggling_count": len(struggling),
        "struggling_top3": struggling[:3],
    }

    if cache_seconds:
        cache.set(cache_key, result, cache_seconds)

    return result