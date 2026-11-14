"""
Signal receivers — capture auditable events and write to the audit log.

Design: `pre_save` stashes the previous state on the instance; `post_save`
compares against it and dispatches the right action name.
"""

from django.contrib.auth.signals import (
    user_logged_in, user_logged_out, user_login_failed,
)
from django.db.models.signals import pre_save, post_save, post_delete
from django.dispatch import receiver
from django.utils import timezone

from .models import AuditAction
from .services import log


# ====================================================================
# Quizzes
# ====================================================================

def _quiz_snapshot(instance):
    """Snapshot the fields we care about when comparing transitions."""
    return {
        "status": instance.status,
        "title": instance.title,
        "owner_id": instance.owner_id,
    }


@receiver(pre_save, dispatch_uid="audit_quiz_pre_save")
def quiz_pre_save(sender, instance, **kwargs):
    # Only handle Quiz instances (not other models)
    if sender.__name__ != "Quiz":
        return
    from quizzes.models import Quiz
    if not isinstance(instance, Quiz):
        return

    if instance.pk:
        try:
            old = Quiz.objects.only("status", "title", "owner_id").get(pk=instance.pk)
            instance._audit_prev_state = _quiz_snapshot(old)
        except Quiz.DoesNotExist:
            instance._audit_prev_state = None
    else:
        instance._audit_prev_state = None


@receiver(post_save, dispatch_uid="audit_quiz_post_save")
def quiz_post_save(sender, instance, created, **kwargs):
    from quizzes.models import Quiz
    if not isinstance(instance, Quiz):
        return

    prev = getattr(instance, "_audit_prev_state", None)
    metadata = {"title": instance.title, "status": instance.status}

    if created:
        log(
            action=AuditAction.QUIZ_CREATED,
            target_type="quizzes.Quiz",
            target_id=instance.pk,
            target_repr=instance.title,
            metadata=metadata,
        )
        return

    # On update: detect status transitions
    prev_status = prev.get("status") if prev else None
    cur_status = instance.status

    if prev_status != cur_status:
        if cur_status == "published":
            log(
                action=AuditAction.QUIZ_PUBLISHED,
                target_type="quizzes.Quiz",
                target_id=instance.pk,
                target_repr=instance.title,
                metadata={**metadata, "from_status": prev_status, "to_status": cur_status},
            )
        elif prev_status == "published" and cur_status == "draft":
            log(
                action=AuditAction.QUIZ_UNPUBLISHED,
                target_type="quizzes.Quiz",
                target_id=instance.pk,
                target_repr=instance.title,
                metadata={**metadata, "from_status": prev_status, "to_status": cur_status},
            )
        elif cur_status == "archived":
            log(
                action=AuditAction.QUIZ_ARCHIVED,
                target_type="quizzes.Quiz",
                target_id=instance.pk,
                target_repr=instance.title,
                metadata={**metadata, "from_status": prev_status, "to_status": cur_status},
            )
        else:
            log(
                action=AuditAction.QUIZ_UPDATED,
                target_type="quizzes.Quiz",
                target_id=instance.pk,
                target_repr=instance.title,
                metadata={**metadata, "from_status": prev_status, "to_status": cur_status},
            )
        return

    # Status unchanged but other fields might have. Only log if meaningful.
    if prev and (prev.get("title") != instance.title or prev.get("owner_id") != instance.owner_id):
        log(
            action=AuditAction.QUIZ_UPDATED,
            target_type="quizzes.Quiz",
            target_id=instance.pk,
            target_repr=instance.title,
            metadata={**metadata, "changed": {
                "title": {"from": prev.get("title"), "to": instance.title},
                "owner_id": {"from": prev.get("owner_id"), "to": instance.owner_id},
            }},
        )


@receiver(post_delete, dispatch_uid="audit_quiz_post_delete")
def quiz_post_delete(sender, instance, **kwargs):
    from quizzes.models import Quiz
    if not isinstance(instance, Quiz):
        return
    log(
        action=AuditAction.QUIZ_DELETED,
        target_type="quizzes.Quiz",
        target_id=instance.pk,
        target_repr=instance.title,
        metadata={"title": instance.title, "status": instance.status},
    )


# ====================================================================
# Questions
# ====================================================================

@receiver(post_save, dispatch_uid="audit_question_post_save")
def question_post_save(sender, instance, created, **kwargs):
    from quizzes.models import Question
    if not isinstance(instance, Question):
        return
    log(
        action=AuditAction.QUESTION_CREATED if created else AuditAction.QUESTION_UPDATED,
        target_type="quizzes.Question",
        target_id=instance.pk,
        target_repr=instance.text[:120] if instance.text else "",
        metadata={"quiz_id": str(instance.quiz_id), "order": instance.order, "points": instance.points},
    )


@receiver(post_delete, dispatch_uid="audit_question_post_delete")
def question_post_delete(sender, instance, **kwargs):
    from quizzes.models import Question
    if not isinstance(instance, Question):
        return
    log(
        action=AuditAction.QUESTION_DELETED,
        target_type="quizzes.Question",
        target_id=instance.pk,
        target_repr=instance.text[:120] if instance.text else "",
        metadata={"quiz_id": str(instance.quiz_id), "order": instance.order},
    )


# ====================================================================
# Assignments
# ====================================================================

@receiver(post_save, dispatch_uid="audit_assignment_post_save")
def assignment_post_save(sender, instance, created, **kwargs):
    from quizzes.models import Assignment
    if not isinstance(instance, Assignment):
        return
    if not created:
        return  # assignments don't have meaningfully-updatable fields
    target = instance.classroom or instance.student
    log(
        action=AuditAction.ASSIGNMENT_CREATED,
        target_type="quizzes.Assignment",
        target_id=instance.pk,
        target_repr=str(target) if target else "",
        metadata={
            "quiz_id": str(instance.quiz_id),
            "classroom_id": str(instance.classroom_id) if instance.classroom_id else None,
            "student_id": str(instance.student_id) if instance.student_id else None,
        },
    )


@receiver(post_delete, dispatch_uid="audit_assignment_post_delete")
def assignment_post_delete(sender, instance, **kwargs):
    from quizzes.models import Assignment
    if not isinstance(instance, Assignment):
        return
    log(
        action=AuditAction.ASSIGNMENT_DELETED,
        target_type="quizzes.Assignment",
        target_id=instance.pk,
        target_repr="",
        metadata={
            "quiz_id": str(instance.quiz_id),
            "classroom_id": str(instance.classroom_id) if instance.classroom_id else None,
            "student_id": str(instance.student_id) if instance.student_id else None,
        },
    )


# ====================================================================
# Classrooms
# ====================================================================

@receiver(post_save, dispatch_uid="audit_classroom_post_save")
def classroom_post_save(sender, instance, created, **kwargs):
    from classrooms.models import Classroom
    if not isinstance(instance, Classroom):
        return
    log(
        action=AuditAction.CLASSROOM_CREATED if created else AuditAction.CLASSROOM_UPDATED,
        target_type="classrooms.Classroom",
        target_id=instance.pk,
        target_repr=instance.name,
        metadata={"name": instance.name, "teacher_id": str(instance.teacher_id)},
    )


@receiver(post_delete, dispatch_uid="audit_classroom_post_delete")
def classroom_post_delete(sender, instance, **kwargs):
    from classrooms.models import Classroom
    if not isinstance(instance, Classroom):
        return
    log(
        action=AuditAction.CLASSROOM_DELETED,
        target_type="classrooms.Classroom",
        target_id=instance.pk,
        target_repr=instance.name,
        metadata={"name": instance.name},
    )


# ====================================================================
# Attempts
# ====================================================================

@receiver(post_save, dispatch_uid="audit_attempt_post_save")
def attempt_post_save(sender, instance, created, **kwargs):
    from attempts.models import Attempt
    if not isinstance(instance, Attempt):
        return
    if created:
        log(
            action=AuditAction.ATTEMPT_STARTED,
            target_type="attempts.Attempt",
            target_id=instance.pk,
            target_repr=f"{instance.student.reg_number if instance.student else '?'} → {instance.quiz.title if instance.quiz else '?'}",
            metadata={
                "student_id": str(instance.student_id),
                "quiz_id": str(instance.quiz_id),
            },
            actor=instance.student if instance.student else None,
        )
    elif instance.status == Attempt.Status.COMPLETED and getattr(instance, "finished_at", None):
        log(
            action=AuditAction.ATTEMPT_COMPLETED,
            target_type="attempts.Attempt",
            target_id=instance.pk,
            target_repr=f"{instance.student.reg_number if instance.student else '?'} → {instance.quiz.title if instance.quiz else '?'}",
            metadata={
                "student_id": str(instance.student_id),
                "quiz_id": str(instance.quiz_id),
                "score": instance.score,
                "max_score": instance.max_score,
            },
            actor=instance.student if instance.student else None,
        )


# ====================================================================
# Auth events
# ====================================================================

@receiver(user_logged_in, dispatch_uid="audit_user_logged_in")
def _on_logged_in(sender, request, user, **kwargs):
    log(
        action=AuditAction.LOGIN_SUCCESS,
        target_type="accounts.User",
        target_id=user.pk,
        target_repr=user.reg_number or user.username,
        actor=user,
    )


@receiver(user_logged_out, dispatch_uid="audit_user_logged_out")
def _on_logged_out(sender, request, user, **kwargs):
    if user is None:
        return
    log(
        action=AuditAction.LOGOUT,
        target_type="accounts.User",
        target_id=user.pk,
        target_repr=user.reg_number or user.username,
        actor=user,
    )


@receiver(user_login_failed, dispatch_uid="audit_user_login_failed")
def _on_login_failed(sender, credentials, request, **kwargs):
    # Never log the password. Only log the attempted username.
    attempted = credentials.get("username", "") if credentials else ""
    log(
        action=AuditAction.LOGIN_FAILED,
        target_type="accounts.User",
        target_id="",
        target_repr=attempted,
        metadata={"username_attempted": attempted},
    )