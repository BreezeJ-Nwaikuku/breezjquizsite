"""
Signal receivers that create notifications on key events.
"""

from django.db.models.signals import post_save
from django.dispatch import receiver


@receiver(post_save, dispatch_uid="notif_quiz_published")
def on_quiz_published(sender, instance, created, **kwargs):
    """
    When a quiz is published, notify every student in the assigned classes
    (or the directly-assigned students).
    """
    from quizzes.models import Quiz, Assignment
    from classrooms.models import ClassMembership
    from .services import notify_many

    if not isinstance(instance, Quiz):
        return
    if instance.status != "published":
        return

    # Get all students who can take this quiz
    classroom_ids = Assignment.objects.filter(
        quiz=instance, classroom__isnull=False,
    ).values_list("classroom_id", flat=True)

    direct_student_ids = Assignment.objects.filter(
        quiz=instance, student__isnull=False,
    ).values_list("student_id", flat=True)

    class_student_ids = ClassMembership.objects.filter(
        classroom_id__in=classroom_ids,
    ).values_list("student_id", flat=True)

    student_ids = set(direct_student_ids) | set(class_student_ids)

    if not student_ids:
        return

    from accounts.models import User
    students = User.objects.filter(id__in=student_ids, is_active=True)

    from django.urls import reverse
    url = reverse("reports:dashboard")

    notify_many(
        students,
        verb=f"New quiz available: {instance.title}",
        url=url,
        target_type="quizzes.Quiz",
        target_id=str(instance.pk),
    )


@receiver(post_save, dispatch_uid="notif_attempt_completed")
def on_attempt_completed(sender, instance, created, **kwargs):
    """
    When an attempt is completed:
    - If the score is below passing, notify the quiz owner.
    - If feedback is released immediately (reveal_answers_after is None),
      notify the student that results are ready.
    """
    from attempts.models import Attempt
    from .services import notify

    if not isinstance(instance, Attempt):
        return
    if created:
        return  # only on update
    if instance.status != Attempt.Status.COMPLETED:
        return
    if instance.finished_at is None:
        return

    quiz = instance.quiz
    student = instance.student

    # 1. If failing, notify the teacher
    if instance.score is not None and instance.max_score:
        pct = (instance.score / instance.max_score) * 100
        if pct < quiz.passing_score_percent:
            from django.urls import reverse
            try:
                url = reverse("reports:result", args=[instance.id])
            except Exception:
                url = ""
            notify(
                quiz.owner,
                verb=f"{student.reg_number or student.username} scored "
                     f"{int(pct)}% on {quiz.title} (below {quiz.passing_score_percent}%)",
                url=url,
                target_type="attempts.Attempt",
                target_id=str(instance.pk),
            )

    # 2. Notify student if feedback is immediately available
    if quiz.reveal_answers_after is None:
        from django.urls import reverse
        try:
            url = reverse("reports:result", args=[instance.id])
        except Exception:
            url = ""
        notify(
            student,
            verb=f"Your results for {quiz.title} are ready",
            url=url,
            target_type="attempts.Attempt",
            target_id=str(instance.pk),
        )


@receiver(post_save, dispatch_uid="notif_quiz_started")
def on_quiz_started(sender, instance, created, **kwargs):
    """
    When a teacher presses START on a quiz, notify every student currently
    in the waiting room. (This is a soft notification — they already get a
    redirect; this just gives them a persistent record.)
    """
    from quizzes.models import Quiz, WaitingRoomEntry
    from .services import notify_many

    if not isinstance(instance, Quiz):
        return
    if created:
        return
    if instance.quiz_started_at is None:
        return

    entries = WaitingRoomEntry.objects.filter(
        quiz=instance, left_at__isnull=True,
    ).select_related("student")

    students = [e.student for e in entries if e.student.is_active]
    if not students:
        return

    notify_many(
        students,
        verb=f"Quiz starting now: {instance.title}",
        target_type="quizzes.Quiz",
        target_id=str(instance.pk),
    )