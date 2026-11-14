from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from .models import Quiz, Assignment
from attempts.models import Attempt

from django.utils import timezone
from django.core.exceptions import PermissionDenied



def quizzes_for_student(user, now=None):
    """Return queryset of quizzes visible to a student, with availability status."""
    now = now or timezone.now()
    from classrooms.models import ClassMembership
    class_ids = ClassMembership.objects.filter(student=user).values_list("classroom_id", flat=True)
    return (
        Quiz.objects.filter(status=Quiz.Status.PUBLISHED)
        .filter(
            Q(assignments__classroom_id__in=list(class_ids)) |
            Q(assignments__student=user)
        )
        .distinct()
        .order_by("-availability_start")
    )


def student_can_attempt(user, quiz, now=None):
    """Return (allowed: bool, reason: str)."""
    now = now or timezone.now()
    if not quiz.can_be_taken_at(now):
        return False, "This quiz is not currently available."
    visible = quizzes_for_student(user, now).filter(pk=quiz.pk).exists()
    if not visible:
        return False, "This quiz is not assigned to you."
    done = Attempt.objects.filter(student=user, quiz=quiz, status__in=["completed", "expired"]).count()
    if done >= quiz.attempt_limit:
        return False, "You have reached the attempt limit for this quiz."
    return True, ""


@transaction.atomic
def publish_quiz(quiz: Quiz):
    errors = quiz.publish_validation_errors()
    if errors:
        return False, errors
    quiz.status = Quiz.Status.PUBLISHED
    quiz.published_at = timezone.now()
    quiz.save(update_fields=["status", "published_at"])
    return True, []


def unpublish_quiz(quiz):
    quiz.status = Quiz.Status.DRAFT
    quiz.save(update_fields=["status"])


def archive_quiz(quiz):
    quiz.status = Quiz.Status.ARCHIVED
    quiz.save(update_fields=["status"])




def soft_delete_quiz(quiz, actor):
    """Soft-delete a quiz. Only the owner or an admin can do this."""
    if not (actor.is_admin or quiz.owner_id == actor.id):
        raise PermissionDenied("Only the quiz owner or an admin can delete this quiz.")

    if quiz.deleted_at is not None:
        return  # already deleted

    quiz.deleted_at = timezone.now()
    quiz.save(update_fields=["deleted_at"])


def restore_quiz(quiz, actor):
    """Restore a soft-deleted quiz. Owner or admin only."""
    if not (actor.is_admin or quiz.owner_id == actor.id):
        raise PermissionDenied("Only the quiz owner or an admin can restore this quiz.")

    if quiz.deleted_at is None:
        return

    quiz.deleted_at = None
    quiz.save(update_fields=["deleted_at"])


def soft_delete_question(question, actor):
    """Soft-delete a question. Owner of the parent quiz or admin only."""
    quiz = question.quiz
    if not (actor.is_admin or quiz.owner_id == actor.id):
        raise PermissionDenied("Only the quiz owner or an admin can delete this question.")

    if question.deleted_at is not None:
        return

    question.deleted_at = timezone.now()
    question.save(update_fields=["deleted_at"])


def restore_question(question, actor):
    """Restore a soft-deleted question."""
    quiz = question.quiz
    if not (actor.is_admin or quiz.owner_id == actor.id):
        raise PermissionDenied("Only the quiz owner or an admin can restore this question.")

    if question.deleted_at is None:
        return

    question.deleted_at = None
    question.save(update_fields=["deleted_at"])


from django.db.models import Count, Avg, Q, Sum
from collections import Counter


def compute_question_analytics(quiz):
    """
    Return per-question analytics for a quiz.

    Each entry in the returned list is:
        {
            "question": Question,
            "position": int,
            "text": str,
            "points": int,
            "total_attempts": int,        # completed attempts that reached this question
            "correct_count": int,
            "incorrect_count": int,
            "unanswered_count": int,
            "correct_rate": float,         # 0.0 – 1.0
            "avg_seconds": float | None,   # average time spent
            "total_seconds": int,
            "choice_distribution": [       # one entry per choice
                {
                    "choice": Choice,
                    "count": int,
                    "percent": float,       # 0.0 – 1.0
                    "is_correct": bool,
                }
            ],
        }
    """
    from attempts.models import Attempt, AttemptQuestion, Answer

    # Only completed attempts count toward analytics
    completed_attempts = Attempt.objects.filter(
        quiz=quiz, status=Attempt.Status.COMPLETED,
    )
    attempt_count = completed_attempts.count()

    if attempt_count == 0:
        # Return empty list — view will show "no data yet"
        return []

    results = []
    questions = quiz.questions.prefetch_related("choices").order_by("order", "id")

    for idx, question in enumerate(questions):
        # AttemptQuestions for this quiz-question across all completed attempts
        aqs = AttemptQuestion.objects.filter(
            question=question,
            attempt__in=completed_attempts,
        ).select_related("answer")

        total = aqs.count()
        if total == 0:
            # Question added after all attempts completed
            results.append({
                "question": question,
                "position": idx + 1,
                "text": question.text,
                "points": question.points,
                "total_attempts": 0,
                "correct_count": 0,
                "incorrect_count": 0,
                "unanswered_count": 0,
                "correct_rate": 0.0,
                "avg_seconds": None,
                "total_seconds": 0,
                "choice_distribution": [],
            })
            continue

        correct = 0
        incorrect = 0
        unanswered = 0
        total_secs = 0.0
        secs_count = 0

        from attempts.models import Answer

        for aq in aqs:
            if aq.answered_at is None:
                unanswered += 1
                continue
            try:
                ans = aq.answer
                if ans.choice_id is None:
                    # Student submitted but chose no answer — count as unanswered
                    unanswered += 1
                elif aq.is_correct:
                    correct += 1
                else:
                    incorrect += 1
            except Answer.DoesNotExist:
                # No answer row at all — count as unanswered
                unanswered += 1

        # Choice distribution
        choice_counts = Counter()
        for aq in aqs:
            try:
                if aq.answer.choice_id:
                    choice_counts[aq.answer.choice_id] += 1
            except Answer.DoesNotExist:
                pass

        distribution = []
        for choice in question.choices.all():
            count = choice_counts.get(choice.pk, 0)
            distribution.append({
                "choice": choice,
                "count": count,
                "percent": (count / total) if total else 0.0,
                "is_correct": choice.is_correct,
            })

        results.append({
            "question": question,
            "position": idx + 1,
            "text": question.text,
            "points": question.points,
            "total_attempts": total,
            "correct_count": correct,
            "incorrect_count": incorrect,
            "unanswered_count": unanswered,
            "answered_count": correct + incorrect,   # ← ADD THIS LINE
            "correct_rate": correct / total if total else 0.0,
            "avg_seconds": (total_secs / secs_count) if secs_count else None,
            "total_seconds": int(total_secs),
            "choice_distribution": distribution,
        })

    return results