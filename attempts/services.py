import random

from django.db import transaction
from django.utils import timezone

from classrooms.models import ClassMembership
from .models import Attempt, AttemptQuestion, Answer, ResultSnapshot
from quizzes.models import Quiz, Choice, Assignment


def quizzes_visible_to_student(student):
    """Published + in window + assigned (via classroom or directly)."""
    now = timezone.now()
    classroom_ids = (
        ClassMembership.objects.filter(student=student)
        .values_list("classroom_id", flat=True)
    )
    quiz_ids = set(
        Assignment.objects.filter(student=student).values_list("quiz_id", flat=True)
    ) | set(
        Assignment.objects.filter(classroom_id__in=classroom_ids).values_list("quiz_id", flat=True)
    )
    return Quiz.objects.filter(
        id__in=quiz_ids,
        status=Quiz.Status.PUBLISHED,
        availability_start__lte=now,
        availability_end__gte=now,
    ).distinct()


def build_attempt(student, quiz):
    """
    Create an in-progress attempt, or return the existing one.
    Enforces:
      - quiz published, in window, assigned
      - quiz has been started by the teacher (quiz_started_at) — B2/admin gate
      - attempt limit not exceeded
    No question timer starts here; start_current_question() is called by the
    take view the first time the student loads the question (B2).
    """
    now = timezone.now()
    if quiz.status != Quiz.Status.PUBLISHED:
        raise PermissionError("Quiz is not open.")
    if not (quiz.availability_start <= now <= quiz.availability_end):
        raise PermissionError("Quiz is outside its availability window.")
    if quiz.quiz_started_at is None:
        raise PermissionError("The quiz has not been started by the teacher yet.")

    classroom_ids = (
        ClassMembership.objects.filter(student=student)
        .values_list("classroom_id", flat=True)
    )
    assigned = (
        Assignment.objects.filter(quiz=quiz, student=student).exists()
        or Assignment.objects.filter(quiz=quiz, classroom_id__in=classroom_ids).exists()
    )
    if not assigned:
        raise PermissionError("You are not assigned to this quiz.")

    with transaction.atomic():
        existing = Attempt.objects.select_for_update().filter(
            student=student, quiz=quiz, status=Attempt.Status.IN_PROGRESS,
        ).first()
        if existing:
            return existing

        used = Attempt.objects.filter(student=student, quiz=quiz).count()
        if used >= quiz.attempt_limit:
            raise PermissionError("Attempt limit reached.")

        attempt = Attempt.objects.create(student=student, quiz=quiz)
        qs = list(quiz.questions.order_by("order", "id"))
        if quiz.randomize_questions:
            random.shuffle(qs)
        for idx, q in enumerate(qs):
            choice_ids = list(q.choices.values_list("id", flat=True))
            if quiz.randomize_choices:
                random.shuffle(choice_ids)
            AttemptQuestion.objects.create(
                attempt=attempt, question=q, position=idx, choice_order=choice_ids,
            )
        return attempt


def start_current_question(aq, quiz):
    """Start (or re-return) the timer for a single question. Idempotent."""
    if aq.started_at is None:
        now = timezone.now()
        aq.started_at = now
        aq.deadline = now + timezone.timedelta(seconds=quiz.question_time_seconds)
        aq.save(update_fields=["started_at", "deadline"])


def current_question(attempt):
    return attempt.questions.filter(answered_at__isnull=True).order_by("position").first()


def submit_answer(student, attempt_id, attempt_question_id, choice_id):
    """
    Record an answer (or 'unanswered' if choice_id is None), finalize or advance.
    Late submissions are recorded as unanswered, per spec.
    """
    with transaction.atomic():
        attempt = Attempt.objects.select_for_update().get(id=attempt_id, student=student)
        if attempt.status != Attempt.Status.IN_PROGRESS:
            return attempt, None
        aq = AttemptQuestion.objects.select_for_update().get(id=attempt_question_id, attempt=attempt)
        start_current_question(aq, attempt.quiz)

        now = timezone.now()
        late = aq.deadline is not None and now > aq.deadline
        choice = None
        if choice_id and not late:
            choice = Choice.objects.get(id=choice_id, question=aq.question)

        if not late and choice is not None:
            Answer.objects.update_or_create(
                attempt_question=aq,
                defaults={"choice": choice, "submitted_at": now},
            )
        elif not Answer.objects.filter(attempt_question=aq).exists():
            Answer.objects.create(attempt_question=aq, choice=None, submitted_at=now)

        aq.answered_at = now
        aq.save(update_fields=["answered_at"])

        return attempt, current_question(attempt)


def finalize_attempt(attempt):
    with transaction.atomic():
        attempt = Attempt.objects.select_for_update().get(pk=attempt.pk)
        if attempt.status != Attempt.Status.IN_PROGRESS:
            return attempt

        quiz = attempt.quiz
        total = 0
        details = []
        for aq in attempt.questions.select_related("question").prefetch_related("answer__choice"):
            pts = 0
            is_correct = False
            try:
                ans = aq.answer
                if ans.choice_id and ans.choice.is_correct:
                    pts = aq.question.points
                    is_correct = True
            except Answer.DoesNotExist:
                pass
            aq.is_correct = is_correct
            aq.points_awarded = pts
            aq.save(update_fields=["is_correct", "points_awarded"])
            total += pts
            details.append({
                "question_id": aq.question_id,
                "position": aq.position,
                "points": pts,
                "max": aq.question.points,
                "is_correct": is_correct,
            })

        attempt.score = total
        attempt.max_score = sum(d["max"] for d in details)
        attempt.status = Attempt.Status.COMPLETED
        attempt.finished_at = timezone.now()
        attempt.save(update_fields=["score", "max_score", "status", "finished_at"])

        ResultSnapshot.objects.update_or_create(
            attempt=attempt,
            defaults={"payload": {
                "score": attempt.score,
                "max_score": attempt.max_score,
                "passing_score_percent": quiz.passing_score_percent,
                "details": details,
            }},
        )
        return attempt


from django.conf import settings
from audit.services import log as audit_log
from audit.models import AuditAction


def check_and_recover(attempt, aq):
    """
    If `aq.deadline` has passed, but within the recovery grace window,
    extend it. Returns one of:
      - ("ok", None)              → deadline hasn't passed, proceed normally
      - ("recovered", new_deadline) → deadline was extended, show recovered banner
      - ("expired", None)          → deadline passed beyond grace, must advance
    """
    now = timezone.now()
    if aq.deadline is None or now < aq.deadline:
        return ("ok", None)

    grace_seconds = getattr(settings, "QUIZ_RECOVERY_GRACE_SECONDS", 90)
    extension_seconds = getattr(settings, "QUIZ_RECOVERY_EXTENSION_SECONDS", 60)

    # How long ago did the deadline pass?
    seconds_past = (now - aq.deadline).total_seconds()

    if seconds_past > grace_seconds:
        return ("expired", None)

    # Extension granted — but only once per question
    if getattr(aq, "_recovery_extended", False):
        return ("expired", None)

    new_deadline = aq.deadline + timezone.timedelta(seconds=extension_seconds)
    aq.deadline = new_deadline
    aq.save(update_fields=["deadline"])

    # Log the recovery
    audit_log(
        action=AuditAction.ATTEMPT_RECOVERED,
        target_type="attempts.AttemptQuestion",
        target_id=aq.pk,
        target_repr=f"{attempt.student.reg_number if attempt.student else '?'} Q{aq.position}",
        metadata={
            "attempt_id": str(attempt.id),
            "student_id": str(attempt.student_id),
            "quiz_id": str(attempt.quiz_id),
            "question_position": aq.position,
            "original_deadline": (aq.deadline - timezone.timedelta(seconds=extension_seconds)).isoformat(),
            "new_deadline": new_deadline.isoformat(),
            "seconds_past_deadline": round(seconds_past, 1),
            "grace_seconds": grace_seconds,
            "extension_seconds": extension_seconds,
        },
        actor=attempt.student,
    )

    return ("recovered", new_deadline)