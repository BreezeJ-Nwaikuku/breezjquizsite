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


from datetime import timedelta

from django.core.cache import cache
from django.db.models import Count, Avg, Q, Max
from django.utils import timezone

from attempts.models import Attempt
from quizzes.models import Quiz, Assignment
from classrooms.models import ClassMembership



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



"""
Dashboard computation — all query logic lives here, not in views or templates.
"""

STUDENT_DASHBOARD_CACHE_SECONDS = 60
TEACHER_DASHBOARD_CACHE_SECONDS = 60


def compute_student_dashboard(student):
    """
    Return a dict of everything the student dashboard needs:
        {
            "available_count": int,
            "completed_count": int,
            "average_score_pct": float | None,
            "overdue_count": int,
            "in_progress": Attempt | None,
            "available": list[Quiz],
            "upcoming": list[Quiz],
            "past_attempts": list[Attempt],
        }
    """
    from attempts.services import quizzes_visible_to_student

    now = timezone.now()

    # Visible quizzes (published + in-window + assigned)
    visible = quizzes_visible_to_student(student)

    # In-progress attempt (only one at a time in current design)
    in_progress = Attempt.objects.filter(
        student=student, status=Attempt.Status.IN_PROGRESS,
    ).select_related("quiz").first()

    # Completed attempts for stats
    completed = Attempt.objects.filter(
        student=student, status=Attempt.Status.COMPLETED,
    )

    completed_count = completed.count()

    # Compute correctly with Sum
    from django.db.models import Sum
    agg = completed.aggregate(ts=Sum("score"), tm=Sum("max_score"))
    ts = agg["ts"] or 0
    tm = agg["tm"] or 0
    average_pct = (ts / tm * 100) if tm > 0 else None

    # Overdue: available quizzes whose close time is < 24h away,
    # where the student hasn't started/completed an attempt
    soon_threshold = now + timedelta(hours=24)
    overdue_count = 0
    for q in visible:
        if q.availability_end and q.availability_end <= soon_threshold:
            # Does the student have any completed attempt for this quiz?
            if not completed.filter(quiz=q).exists():
                overdue_count += 1

    # Upcoming: assigned quizzes with availability_start in the next 24h
    # (already filtered to visible — so use a broader query here)
    classroom_ids = ClassMembership.objects.filter(
        student=student,
    ).values_list("classroom_id", flat=True)
    assigned_quiz_ids = list(
        Assignment.objects.filter(student=student).values_list("quiz_id", flat=True)
    ) + list(
        Assignment.objects.filter(classroom_id__in=classroom_ids).values_list("quiz_id", flat=True)
    )
    upcoming = Quiz.objects.filter(
        id__in=assigned_quiz_ids,
        status=Quiz.Status.PUBLISHED,
        availability_start__gt=now,
        availability_start__lte=now + timedelta(hours=24),
    ).order_by("availability_start")[:5]

    # Past attempts (last 10, newest first)
    past_attempts = completed.select_related("quiz").order_by("-finished_at")[:10]

    return {
        "available_count": visible.count(),
        "completed_count": completed_count,
        "average_score_pct": round(average_pct, 1) if average_pct is not None else None,
        "overdue_count": overdue_count,
        "in_progress": in_progress,
        "available": list(visible.select_related("owner")[:20]),
        "upcoming": list(upcoming),
        "past_attempts": list(past_attempts),
    }


def compute_teacher_dashboard(teacher):
    """
    Return a dict of everything the teacher dashboard needs:
        {
            "live_quiz_count": int,
            "attempts_today": int,
            "average_pct": float | None,
            "below_passing_count": int,
            "quizzes": list[Quiz],
            "live_quizzes": list[Quiz],
            "upcoming_quizzes": list[Quiz],
            "students_needing_attention": list[dict],
        }
    """
    now = timezone.now()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

    # Teacher's quizzes with attempt counts
    quizzes = Quiz.objects.filter(owner=teacher).annotate(
        attempt_count=Count("attempts"),
        avg_score=Avg("attempts__score"),
    ).order_by("-created_at")

    live_quiz_count = quizzes.filter(
        status=Quiz.Status.PUBLISHED,
        availability_start__lte=now,
        availability_end__gte=now,
    ).count()

    # Attempts made today (any of the teacher's quizzes)
    attempts_today = Attempt.objects.filter(
        quiz__owner=teacher, started_at__gte=today_start,
    ).count()

    # Overall average across all completed attempts on this teacher's quizzes
    completed = Attempt.objects.filter(
        quiz__owner=teacher, status=Attempt.Status.COMPLETED,
    )
    from django.db.models import Sum
    agg = completed.aggregate(ts=Sum("score"), tm=Sum("max_score"))
    ts = agg["ts"] or 0
    tm = agg["tm"] or 0
    average_pct = (ts / tm * 100) if tm > 0 else None

    # Students below passing score (their most recent completed attempt)
    below_passing = []
    seen_student_ids = set()
    for attempt in completed.select_related("student", "quiz").order_by("-finished_at"):
        if attempt.student_id in seen_student_ids:
            continue
        seen_student_ids.add(attempt.student_id)
        if attempt.max_score and attempt.score is not None:
            pct = (attempt.score / attempt.max_score) * 100
            if pct < (attempt.quiz.passing_score_percent or 50):
                below_passing.append({
                    "student": attempt.student,
                    "attempt": attempt,
                    "quiz": attempt.quiz,
                    "score_pct": round(pct, 1),
                })
        if len(below_passing) >= 10:
            break

    # Live quizzes (published, in-window)
    live_quizzes = quizzes.filter(
        status=Quiz.Status.PUBLISHED,
        availability_start__lte=now,
        availability_end__gte=now,
    )[:5]

    # Upcoming quizzes (published, opens in next 24h)
    upcoming_quizzes = quizzes.filter(
        status=Quiz.Status.PUBLISHED,
        availability_start__gt=now,
        availability_start__lte=now + timedelta(hours=24),
    ).order_by("availability_start")[:5]

    return {
        "live_quiz_count": live_quiz_count,
        "attempts_today": attempts_today,
        "average_pct": round(average_pct, 1) if average_pct is not None else None,
        "below_passing_count": len(below_passing),
        "quizzes": list(quizzes),
        "live_quizzes": list(live_quizzes),
        "upcoming_quizzes": list(upcoming_quizzes),
        "students_needing_attention": below_passing[:5],
    }