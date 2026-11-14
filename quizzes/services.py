from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from .models import Quiz, Assignment
from attempts.models import Attempt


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