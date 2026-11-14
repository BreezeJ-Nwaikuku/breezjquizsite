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






# ====================================================================
# Question bank: copy functions
# ====================================================================
#
# These are the only correct ways to move questions between a quiz
# and the bank. Each function:
#   - Enforces ownership (actor must own the resource or be admin)
#   - Runs in a transaction (no partial writes)
#   - Writes to the audit log
#   - Returns the created Question or BankQuestion
#
# Copying is a SNAPSHOT: editing a bank question does not change any
# quiz question that was copied from it, and vice versa. This preserves
# historical attempt data when teachers experiment in the bank.

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Max

from audit.services import log as audit_log
from audit.models import AuditAction


def next_question_order(quiz):
    """
    Return the next available order value for a new question in `quiz`.

    Respects soft-deleted questions: a soft-deleted question at order 3
    does not block a new question at order 3, because the unique constraint
    is conditional on `deleted_at IS NULL`.
    """
    from .models import Question
    current_max = Question.all_objects.filter(quiz=quiz).aggregate(
        m=Max("order")
    )["m"]
    return (current_max or 0) + 1


# ============================================================================
# Question bank operations
# ============================================================================

from audit.models import AuditAction
from audit.services import log as audit_log


def save_question_to_bank(question, owner):
    """
    Copy a quiz Question (and all its Choice rows) into the owner's bank.

    Returns the new BankQuestion instance.

    Raises PermissionDenied if the caller is not the quiz owner and not an admin.

    Snapshot semantics: edits to the source quiz question after this call
    do not affect the bank copy.
    """
    from django.core.exceptions import PermissionDenied
    from django.db import transaction
    from .models import BankQuestion, BankChoice

    if not (owner.is_admin or question.quiz.owner_id == owner.id):
        raise PermissionDenied(
            "Only the quiz owner or an admin can save this question to the bank."
        )

    with transaction.atomic():
        bq = BankQuestion.objects.create(
            owner=owner,
            text=question.text,
            explanation=question.explanation,
            points=question.points,
            tags="",
            is_active=True,
        )
        for choice in question.choices.all():
            BankChoice.objects.create(
                bank_question=bq,
                text=choice.text,
                is_correct=choice.is_correct,
                order=choice.order,
            )

    audit_log(
        action=AuditAction.BANK_QUESTION_SAVED,
        target_type="quizzes.BankQuestion",
        target_id=bq.pk,
        target_repr=bq.text[:120],
        metadata={
            "source_quiz_id": str(question.quiz_id),
            "source_question_id": question.pk,
            "choices_copied": bq.choices.count(),
        },
        actor=owner,
    )

    return bq


def copy_bank_to_question(bank_question, quiz, owner, order=None):
    """
    Copy a BankQuestion (and its BankChoice rows) into a quiz as a new Question.

    Returns the new Question instance.

    `order` — if None, appends to the end (max_order + 1).
              If provided, uses the given value (caller must ensure no conflict).

    Raises PermissionDenied if the caller doesn't own the bank question or quiz.
    """
    from django.core.exceptions import PermissionDenied
    from django.db import transaction
    from django.db.models import Max
    from .models import Question, Choice

    if not (owner.is_admin or bank_question.owner_id == owner.id):
        raise PermissionDenied("You don't own this bank question.")

    if not (owner.is_admin or quiz.owner_id == owner.id):
        raise PermissionDenied("You don't own this quiz.")

    with transaction.atomic():
        if order is None:
            current_max = Question.objects.filter(quiz=quiz).aggregate(
                m=Max("order"),
            )["m"]
            order = (current_max or 0) + 1

        q = Question.objects.create(
            quiz=quiz,
            text=bank_question.text,
            explanation=bank_question.explanation,
            points=bank_question.points,
            order=order,
        )
        for bc in bank_question.choices.all():
            Choice.objects.create(
                question=q,
                text=bc.text,
                is_correct=bc.is_correct,
                order=bc.order,
            )

    audit_log(
        action=AuditAction.BANK_QUESTION_ADDED_TO_QUIZ,
        target_type="quizzes.Question",
        target_id=q.pk,
        target_repr=q.text[:120],
        metadata={
            "bank_question_id": bank_question.pk,
            "quiz_id": str(quiz.pk),
            "order": order,
            "choices_copied": q.choices.count(),
        },
        actor=owner,
    )

    return q


def bulk_copy_bank_to_quiz(bank_questions, quiz, owner, start_order=None):
    """
    Copy multiple BankQuestions into a quiz in one transaction.

    Returns a list of created Question instances.

    `start_order` — if None, appends to the end. If provided, assigns
                    sequential orders starting at start_order.

    Raises PermissionDenied on the first unauthorized access.
    """
    from django.core.exceptions import PermissionDenied
    from django.db import transaction
    from django.db.models import Max
    from .models import Question

    for bq in bank_questions:
        if not (owner.is_admin or bq.owner_id == owner.id):
            raise PermissionDenied(
                f"You don't own bank question '{bq.text[:50]}'."
            )

    if not (owner.is_admin or quiz.owner_id == owner.id):
        raise PermissionDenied("You don't own this quiz.")

    with transaction.atomic():
        if start_order is None:
            current_max = Question.objects.filter(quiz=quiz).aggregate(
                m=Max("order"),
            )["m"]
            next_order = (current_max or 0) + 1
        else:
            next_order = start_order

        created = []
        for bq in bank_questions:
            q = copy_bank_to_question(bq, quiz, owner, order=next_order)
            created.append(q)
            next_order += 1

    return created


def deactivate_bank_question(bank_question, owner):
    """Soft-deactivate a bank question. It won't appear in the picker."""
    from django.core.exceptions import PermissionDenied

    if not (owner.is_admin or bank_question.owner_id == owner.id):
        raise PermissionDenied("You don't own this bank question.")

    if not bank_question.is_active:
        return  # already inactive

    bank_question.is_active = False
    bank_question.save(update_fields=["is_active", "updated_at"])

    audit_log(
        action=AuditAction.BANK_QUESTION_DEACTIVATED,
        target_type="quizzes.BankQuestion",
        target_id=bank_question.pk,
        target_repr=bank_question.text[:120],
        metadata={},
        actor=owner,
    )


def reactivate_bank_question(bank_question, owner):
    """Reverse of deactivate_bank_question."""
    from django.core.exceptions import PermissionDenied

    if not (owner.is_admin or bank_question.owner_id == owner.id):
        raise PermissionDenied("You don't own this bank question.")

    if bank_question.is_active:
        return

    bank_question.is_active = True
    bank_question.save(update_fields=["is_active", "updated_at"])

    audit_log(
        action=AuditAction.BANK_QUESTION_REACTIVATED,
        target_type="quizzes.BankQuestion",
        target_id=bank_question.pk,
        target_repr=bank_question.text[:120],
        metadata={},
        actor=owner,
    )


def search_bank_questions(owner, query="", tags="", active_only=True):
    """
    Search the given owner's bank questions.

    `query` — substring match on question text (case-insensitive).
    `tags`  — comma-separated list of tags. Question must contain ALL tags
              (AND search). Empty string means no tag filter.
    `active_only` — if True, only return active questions.
    """
    from django.db.models import Q
    from .models import BankQuestion

    qs = BankQuestion.objects.filter(owner=owner)

    if active_only:
        qs = qs.filter(is_active=True)

    if query:
        qs = qs.filter(Q(text__icontains=query) | Q(explanation__icontains=query))

    if tags:
        for tag in [t.strip() for t in tags.split(",") if t.strip()]:
            qs = qs.filter(tags__icontains=tag)

    return qs.order_by("-updated_at")