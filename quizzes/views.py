from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .forms import QuizForm, QuestionForm, ChoiceFormSet, AssignmentForm
from .models import Assignment, Quiz, Question

from .services import soft_delete_quiz, restore_quiz, soft_delete_question, restore_question



def _owns_or_admin(user, quiz):
    return user.is_admin or quiz.owner_id == user.id


@login_required
def quiz_list(request):
    if request.user.is_admin:
        qs = Quiz.objects.all()
    elif request.user.is_teacher:
        qs = Quiz.objects.filter(owner=request.user)
    else:
        return redirect("reports:dashboard")
    return render(request, "teacher/quiz_list.html", {"quizzes": qs.select_related("owner")})


@login_required
def quiz_create(request):
    if not (request.user.is_teacher or request.user.is_admin):
        return redirect("reports:dashboard")
    form = QuizForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        quiz = form.save(commit=False)
        quiz.owner = request.user
        quiz.save()
        messages.success(request, "Quiz created. Add questions next.")
        return redirect("quizzes:edit", pk=quiz.pk)
    return render(request, "teacher/quiz_form.html", {"form": form})


@login_required
def quiz_edit(request, pk):
    quiz = get_object_or_404(Quiz, pk=pk)
    if not _owns_or_admin(request.user, quiz):
        raise PermissionDenied
    form = QuizForm(request.POST or None, instance=quiz)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Quiz saved.")
        return redirect("quizzes:edit", pk=quiz.pk)
    return render(request, "teacher/quiz_form.html", {
        "form": form, "quiz": quiz,
        "questions": quiz.questions.prefetch_related("choices").all(),
    })


@login_required
def question_create(request, quiz_pk):
    quiz = get_object_or_404(Quiz, pk=quiz_pk)
    if not _owns_or_admin(request.user, quiz):
        raise PermissionDenied
    if request.method == "POST":
        form = QuestionForm(request.POST)
        formset = ChoiceFormSet(request.POST)
        if form.is_valid() and formset.is_valid():
            with transaction.atomic():
                q = form.save(commit=False)
                q.quiz = quiz
                if not q.order:
                    from django.db.models import Max
                    nxt = Question.objects.filter(quiz=quiz).aggregate(Max("order"))["order__max"]
                    q.order = (nxt or 0) + 1
                q.save()
                formset.instance = q
                formset.save()
            messages.success(request, "Question added.")
            return redirect("quizzes:edit", pk=quiz.pk)
    else:
        form = QuestionForm()
        formset = ChoiceFormSet()
    return render(request, "teacher/question_form.html", {
        "quiz": quiz, "form": form, "formset": formset,
    })


@login_required
def question_edit(request, quiz_pk, question_pk):
    quiz = get_object_or_404(Quiz, pk=quiz_pk)
    if not _owns_or_admin(request.user, quiz):
        raise PermissionDenied
    question = get_object_or_404(Question, pk=question_pk, quiz=quiz)
    if request.method == "POST":
        form = QuestionForm(request.POST, instance=question)
        formset = ChoiceFormSet(request.POST, instance=question)
        if form.is_valid() and formset.is_valid():
            with transaction.atomic():
                form.save()
                formset.save()
            messages.success(request, "Question updated.")
            return redirect("quizzes:edit", pk=quiz.pk)
    else:
        form = QuestionForm(instance=question)
        formset = ChoiceFormSet(instance=question)
    return render(request, "teacher/question_form.html", {
        "quiz": quiz, "question": question, "form": form, "formset": formset,
    })


@login_required
def quiz_publish(request, pk):
    quiz = get_object_or_404(Quiz, pk=pk)
    if not _owns_or_admin(request.user, quiz):
        raise PermissionDenied
    if request.method != "POST":
        return redirect("quizzes:edit", pk=quiz.pk)
    errors = quiz.publish_validation_errors()
    if errors:
        for e in errors:
            messages.error(request, e)
        return redirect("quizzes:edit", pk=quiz.pk)
    quiz.status = Quiz.Status.PUBLISHED
    quiz.published_at = timezone.now()
    quiz.save(update_fields=["status", "published_at"])
    messages.success(request, "Quiz published.")
    return redirect("quizzes:edit", pk=quiz.pk)


@login_required
def quiz_unpublish(request, pk):
    quiz = get_object_or_404(Quiz, pk=pk)
    if not _owns_or_admin(request.user, quiz):
        raise PermissionDenied
    if request.method == "POST":
        quiz.status = Quiz.Status.DRAFT
        quiz.save(update_fields=["status"])
    return redirect("quizzes:edit", pk=quiz.pk)


@login_required
def quiz_archive(request, pk):
    quiz = get_object_or_404(Quiz, pk=pk)
    if not _owns_or_admin(request.user, quiz):
        raise PermissionDenied
    if request.method == "POST":
        quiz.status = Quiz.Status.ARCHIVED
        quiz.save(update_fields=["status"])
    return redirect("quizzes:edit", pk=quiz.pk)



@login_required
def quiz_delete(request, pk):
    """Soft-delete a quiz. Moves to trash."""
    quiz = get_object_or_404(Quiz.all_objects, pk=pk)
    if not _owns_or_admin(request.user, quiz):
        raise PermissionDenied
    if request.method == "POST":
        soft_delete_quiz(quiz, request.user)
        messages.success(
            request,
            f'"{quiz.title}" moved to trash. You can restore it from the Trash page within 30 days.',
        )
        return redirect("quizzes:list")
    return render(request, "teacher/quiz_delete_confirm.html", {"quiz": quiz})


@login_required
def quiz_restore(request, pk):
    """Restore a soft-deleted quiz from trash."""
    quiz = get_object_or_404(Quiz.all_objects, pk=pk)
    if not _owns_or_admin(request.user, quiz):
        raise PermissionDenied
    if request.method == "POST":
        restore_quiz(quiz, request.user)
        messages.success(request, f'"{quiz.title}" restored.')
        return redirect("quizzes:trash")
    return redirect("quizzes:trash")


@login_required
def quiz_trash(request):
    """List soft-deleted quizzes owned by the current user (or all, for admin)."""
    if request.user.is_admin:
        qs = Quiz.all_objects.filter(deleted_at__isnull=False).order_by("-deleted_at")
    elif request.user.is_teacher:
        qs = Quiz.all_objects.filter(
            owner=request.user, deleted_at__isnull=False,
        ).order_by("-deleted_at")
    else:
        raise PermissionDenied

    return render(request, "teacher/quiz_trash.html", {"quizzes": qs})


@login_required
def question_delete(request, quiz_pk, question_pk):
    """Soft-delete a single question."""
    quiz = get_object_or_404(Quiz, pk=quiz_pk)
    if not _owns_or_admin(request.user, quiz):
        raise PermissionDenied
    question = get_object_or_404(Question.all_objects, pk=question_pk, quiz=quiz)
    if request.method == "POST":
        soft_delete_question(question, request.user)
        messages.success(request, "Question moved to trash.")
        return redirect("quizzes:edit", pk=quiz.pk)
    return redirect("quizzes:edit", pk=quiz.pk)


@login_required
def quiz_assign(request, pk):
    quiz = get_object_or_404(Quiz, pk=pk)
    if not _owns_or_admin(request.user, quiz):
        raise PermissionDenied
    form = AssignmentForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.instance.quiz = quiz
        form.save()
        messages.success(request, "Assignment added.")
        return redirect("quizzes:assign", pk=quiz.pk)
    return render(request, "teacher/quiz_assign.html", {
        "quiz": quiz, "form": form,
        "assignments": quiz.assignments.select_related("classroom", "student"),
    })


@login_required
def start_quiz(request, pk):
    """
    Admin/teacher presses Start. Sets quiz_started_at = now() exactly once.
    Idempotent: pressing twice does not move the timestamp.
    """
    quiz = get_object_or_404(Quiz, pk=pk)
    if not _owns_or_admin(request.user, quiz):
        raise PermissionDenied
    if request.method != "POST":
        return redirect("reports:dashboard")
    if quiz.status != Quiz.Status.PUBLISHED:
        messages.error(request, "Publish the quiz before starting it.")
        return redirect("quizzes:edit", pk=quiz.pk)
    if not quiz.can_be_taken_at():
        messages.error(request, "Quiz is outside its availability window.")
        return redirect("quizzes:edit", pk=quiz.pk)
    if quiz.quiz_started_at is None:
        quiz.quiz_started_at = timezone.now()
        quiz.save(update_fields=["quiz_started_at"])
        messages.success(request, "Quiz started. Students are being released now.")
    else:
        messages.info(request, f"Quiz was already started at {quiz.quiz_started_at:%H:%M:%S}.")
    return redirect("quizzes:waiting_room_admin", pk=quiz.pk)


@login_required
def waiting_room_admin(request, pk):
    """Admin/teacher view: watch the room, press Start, see who's in."""
    quiz = get_object_or_404(Quiz, pk=pk)
    if not _owns_or_admin(request.user, quiz):
        raise PermissionDenied
    return render(request, "teacher/waiting_room_admin.html", {"quiz": quiz})


@login_required
def quiz_unassign(request, pk, assignment_pk):
    quiz = get_object_or_404(Quiz, pk=pk)
    if not _owns_or_admin(request.user, quiz):
        raise PermissionDenied
    if request.method == "POST":
        Assignment.objects.filter(pk=assignment_pk, quiz=quiz).delete()
        messages.success(request, "Assignment removed.")
    return redirect("quizzes:assign", pk=quiz.pk)


from .services import compute_question_analytics


@login_required
def quiz_analytics(request, pk):
    """Per-question analytics for a quiz. Teacher (owner) or admin only."""
    quiz = get_object_or_404(Quiz, pk=pk)
    if not _owns_or_admin(request.user, quiz):
        raise PermissionDenied

    analytics = compute_question_analytics(quiz)

    # Compute class-level summary
    if analytics:
        total_questions = len(analytics)
        total_correct = sum(a["correct_count"] for a in analytics)
        total_answered = sum(
            a["correct_count"] + a["incorrect_count"] + a["unanswered_count"]
            for a in analytics
        )
        overall_rate = (total_correct / total_answered) if total_answered else 0.0
    else:
        total_questions = 0
        total_correct = 0
        overall_rate = 0.0

    return render(request, "teacher/quiz_analytics.html", {
        "quiz": quiz,
        "analytics": analytics,
        "total_questions": total_questions,
        "total_correct": total_correct,
        "overall_rate": overall_rate,
    })