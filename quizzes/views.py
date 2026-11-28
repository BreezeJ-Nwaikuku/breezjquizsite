from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .forms import QuizForm, QuestionForm, ChoiceFormSet
from .models import Assignment, Quiz, Question

from django.core.paginator import Paginator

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


# @login_required
# def quiz_bulk_add_from_bank(request, pk):
#     """
#     Two-stage flow:
#     - GET: show a picker with checkboxes for every bank question this teacher owns.
#     - POST: either copy selected questions, OR randomize from the bank.
#     """
#     from .models import BankQuestion
#     from .forms import BulkAddFromBankForm
#     from .services import bulk_copy_bank_to_quiz
#     import random
#     from django.db.models import Max

#     quiz = get_object_or_404(Quiz, pk=pk)
#     if not _owns_or_admin(request.user, quiz):
#         raise PermissionDenied

#     # Load the teacher's active bank questions
#     bank_qs = BankQuestion.objects.filter(
#         owner=request.user, is_active=True,
#     ).prefetch_related("choices").order_by("-updated_at")

#     q = request.GET.get("q", "").strip()
#     if q:
#         from django.db.models import Q
#         bank_qs = bank_qs.filter(
#             Q(text__icontains=q) | Q(tags__icontains=q) | Q(explanation__icontains=q)
#         )
#     tag = request.GET.get("tag", "").strip()
#     if tag:
#         bank_qs = bank_qs.filter(tags__icontains=tag)

#     if request.method == "POST":
#         # --- 1. HANDLE THE RANDOMIZER ---
#         if "randomize" in request.POST:
#             count = int(request.POST.get("count", 5))
#             random_tag = request.POST.get("tag", "").strip()
            
#             pool = list(BankQuestion.objects.filter(owner=request.user, is_active=True))
#             if random_tag:
#                 pool = [bq for bq in pool if random_tag.lower() in bq.tags.lower()]
                
#             if len(pool) < count:
#                 messages.error(request, f"Not enough questions. Requested {count}, found {len(pool)}.")
#                 return redirect("quizzes:bulk_add_from_bank", pk=quiz.pk)

#             selected = random.sample(pool, count)
#             next_order = (Question.objects.filter(quiz=quiz).aggregate(Max('order'))['order__max'] or 0) + 1

#             for bq in selected:
#                 new_q = Question.objects.create(
#                     quiz=quiz, text=bq.text, explanation=bq.explanation, points=bq.points, order=next_order
#                 )
#                 for bc in bq.choices.all():
#                     Choice.objects.create(
#                         question=new_q, text=bc.text, is_correct=bc.is_correct, order=bc.order
#                     )
#                 next_order += 1

#             messages.success(request, f"Successfully imported {count} random questions.")
#             return redirect("quizzes:edit", pk=quiz.pk)

#         # --- 2. HANDLE MANUAL SELECTION ---
#         form = BulkAddFromBankForm(request.POST, bank_questions=bank_qs)
#         if form.is_valid():
#             selected_ids = form.cleaned_data["selected"]
#             bank_questions = list(
#                 BankQuestion.objects.filter(
#                     pk__in=selected_ids,
#                     owner=request.user,
#                     is_active=True,
#                 )
#             )

#             if not bank_questions:
#                 messages.warning(request, "None of the selected questions are valid.")
#                 return redirect("quizzes:bulk_add_from_bank", pk=quiz.pk)

#             try:
#                 created = bulk_copy_bank_to_quiz(bank_questions, quiz, owner=request.user)
#                 messages.success(
#                     request,
#                     f"Added {len(created)} question{'s' if len(created) != 1 else ''} "
#                     f"from your bank to this quiz."
#                 )
#                 return redirect("quizzes:edit", pk=quiz.pk)
#             except ValueError as e:
#                 messages.error(request, str(e))
#     else:
#         form = BulkAddFromBankForm(bank_questions=bank_qs)

#     return render(request, "teacher/bank_picker_2.html", {
#         "quiz": quiz,
#         "form": form,
#         "bank_count": bank_qs.count(),
#         "q": q,
#         "tag": tag,
#     })
    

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
    """
    Assign a quiz to multiple classrooms and/or individual students.
    Idempotent: assigning the same class twice doesn't create a duplicate.
    """
    from django.db import transaction
    from .models import Assignment
    from .forms import BulkAssignmentForm

    quiz = get_object_or_404(Quiz, pk=pk)
    if not _owns_or_admin(request.user, quiz):
        raise PermissionDenied

    if request.method == "POST":
        form = BulkAssignmentForm(request.POST, teacher=quiz.owner)
        if form.is_valid():
            classrooms = form.cleaned_data["classrooms"]
            students = form.cleaned_data["students"]

            created_classrooms = 0
            created_students = 0
            skipped = 0

            with transaction.atomic():
                for classroom in classrooms:
                    _, was_created = Assignment.objects.get_or_create(
                        quiz=quiz, classroom=classroom,
                    )
                    if was_created:
                        created_classrooms += 1
                    else:
                        skipped += 1

                for student in students:
                    _, was_created = Assignment.objects.get_or_create(
                        quiz=quiz, student=student,
                    )
                    if was_created:
                        created_students += 1
                    else:
                        skipped += 1

            parts = []
            if created_classrooms:
                parts.append(f"{created_classrooms} classroom{'s' if created_classrooms != 1 else ''}")
            if created_students:
                parts.append(f"{created_students} student{'s' if created_students != 1 else ''}")
            if skipped:
                parts.append(f"{skipped} already assigned")

            if parts:
                messages.success(request, "Assigned: " + ", ".join(parts) + ".")
            else:
                messages.info(request, "Nothing new to assign.")

            return redirect("quizzes:assign", pk=quiz.pk)
    else:
        form = BulkAssignmentForm(teacher=quiz.owner)

    # Existing assignments for the list below the form
    assignments = quiz.assignments.select_related("classroom", "student").order_by("created_at")

    # Count students per classroom for the "N students will see this" hint
    from classrooms.models import ClassMembership
    classroom_student_counts = {}
    for a in assignments:
        if a.classroom_id:
            classroom_student_counts[a.classroom_id] = ClassMembership.objects.filter(
                classroom_id=a.classroom_id,
            ).count()

    return render(request, "teacher/quiz_assign.html", {
        "quiz": quiz,
        "form": form,
        "assignments": assignments,
        "classroom_student_counts": classroom_student_counts,
    })


@login_required
def quiz_unassign(request, quiz_pk, assignment_pk):
    """Remove one assignment from a quiz. POST-only."""
    from .models import Assignment

    quiz = get_object_or_404(Quiz, pk=quiz_pk)
    if not _owns_or_admin(request.user, quiz):
        raise PermissionDenied

    if request.method != "POST":
        return redirect("quizzes:assign", pk=quiz.pk)

    assignment = get_object_or_404(Assignment, pk=assignment_pk, quiz=quiz)
    target = assignment.classroom.name if assignment.classroom else (
        assignment.student.reg_number or assignment.student.username
    )
    assignment.delete()
    messages.success(request, f"Unassigned: {target}.")
    return redirect("quizzes:assign", pk=quiz.pk)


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


@login_required
def bank_list(request):
    """
    Teacher's personal question bank. Lists BankQuestion entries owned by
    the current user, with search, tag filter, active toggle, and sort.
    """
    if not request.user.is_teacher and not request.user.is_admin:
        raise PermissionDenied

    from .models import BankQuestion

    qs = BankQuestion.objects.filter(owner=request.user).prefetch_related("choices")

    # Filter: active only by default
    show_inactive = request.GET.get("inactive") == "1"
    if not show_inactive:
        qs = qs.filter(is_active=True)

    # Filter: search text or tags
    q = request.GET.get("q", "").strip()
    if q:
        from django.db.models import Q
        qs = qs.filter(
            Q(text__icontains=q) |
            Q(tags__icontains=q) |
            Q(explanation__icontains=q)
        )

    # Filter: specific tag
    tag = request.GET.get("tag", "").strip()
    if tag:
        qs = qs.filter(tags__icontains=tag)

    # Sort
    sort = request.GET.get("sort", "-updated_at")
    allowed_sorts = {
        "-updated_at": "-updated_at",
        "updated_at": "updated_at",
        "-points": "-points",
        "text": "text",
    }
    qs = qs.order_by(allowed_sorts.get(sort, "-updated_at"))

    # Collect all distinct tags for this user's bank (for the filter sidebar)
    all_tags = set()
    for tags_str in BankQuestion.objects.filter(
        owner=request.user, is_active=True,
    ).values_list("tags", flat=True):
        if tags_str:
            for t in tags_str.split(","):
                t = t.strip()
                if t:
                    all_tags.add(t)
    all_tags = sorted(all_tags)

    paginator = Paginator(qs, 25)
    page = paginator.get_page(request.GET.get("page"))

    return render(request, "teacher/bank_list.html", {
        "page": page,
        "q": q,
        "tag": tag,
        "sort": sort,
        "show_inactive": show_inactive,
        "all_tags": all_tags,
        "total_active": BankQuestion.objects.filter(
            owner=request.user, is_active=True,
        ).count(),
        "total_inactive": BankQuestion.objects.filter(
            owner=request.user, is_active=False,
        ).count(),
    })


@login_required
def bank_create(request):
    """Create a new bank question with choices."""
    if not request.user.is_teacher and not request.user.is_admin:
        raise PermissionDenied

    from .forms import BankQuestionForm, BankChoiceFormSet

    if request.method == "POST":
        form = BankQuestionForm(request.POST)
        formset = BankChoiceFormSet(request.POST)
        if form.is_valid() and formset.is_valid():
            with transaction.atomic():
                bq = form.save(commit=False)
                bq.owner = request.user
                bq.save()
                formset.instance = bq
                formset.save()
            messages.success(request, "Bank question created.")
            return redirect("quizzes:bank_list")
    else:
        form = BankQuestionForm()
        formset = BankChoiceFormSet()

    return render(request, "teacher/bank_form.html", {
        "form": form,
        "formset": formset,
        "action": "Create",
    })


@login_required
def bank_edit(request, pk):
    """Edit an existing bank question owned by the current user."""
    from .models import BankQuestion
    from .forms import BankQuestionForm, BankChoiceFormSet

    bq = get_object_or_404(BankQuestion, pk=pk)

    if not (request.user.is_admin or bq.owner_id == request.user.id):
        raise PermissionDenied

    if request.method == "POST":
        form = BankQuestionForm(request.POST, instance=bq)
        formset = BankChoiceFormSet(request.POST, instance=bq)
        if form.is_valid() and formset.is_valid():
            with transaction.atomic():
                form.save()
                formset.save()
            messages.success(request, "Bank question updated.")
            return redirect("quizzes:bank_list")
    else:
        form = BankQuestionForm(instance=bq)
        formset = BankChoiceFormSet(instance=bq)

    return render(request, "teacher/bank_form.html", {
        "form": form,
        "formset": formset,
        "bq": bq,
        "action": "Edit",
    })


@login_required
def bank_delete(request, pk):
    """Delete a bank question. POST-only."""
    from .models import BankQuestion

    bq = get_object_or_404(BankQuestion, pk=pk)

    if not (request.user.is_admin or bq.owner_id == request.user.id):
        raise PermissionDenied

    if request.method != "POST":
        return redirect("quizzes:bank_list")

    # Note: The bank question and its choices cascade-delete.
    # Quizzes that already copied this question are NOT affected —
    # they have their own Question + Choice rows that were copies.
    title = bq.text[:60]
    bq.delete()
    messages.success(request, f'Bank question "{title}" deleted.')
    return redirect("quizzes:bank_list")


@login_required
def bank_save_from_question(request, quiz_pk, question_pk):
    """
    Save a quiz question (and its choices) to the current teacher's bank.
    POST-only. Owner or admin only.
    """
    from .models import Question
    from .services import save_question_to_bank

    quiz = get_object_or_404(Quiz, pk=quiz_pk)
    if not _owns_or_admin(request.user, quiz):
        raise PermissionDenied

    if request.method != "POST":
        return redirect("quizzes:edit", pk=quiz.pk)

    question = get_object_or_404(Question, pk=question_pk, quiz=quiz)

    try:
        bq = save_question_to_bank(question, owner=request.user)
        messages.success(
            request,
            f'Question saved to your bank: "{bq.text[:60]}" '
            f'({bq.choices.count()} choices).',
        )
    except ValueError as e:
        messages.error(request, str(e))

    return redirect("quizzes:edit", pk=quiz.pk)


@login_required
def bank_picker_json(request):
    """
    Returns JSON list of the current teacher's active bank questions, for
    the "Add from bank" modal on the quiz edit page.

    Query params:
        q   — optional search string (filters text and tags)

    Returns:
        {
          "questions": [
            {
              "id": int,
              "text": str,
              "points": int,
              "tags": str,
              "choices_count": int,
              "correct": str,  # text of the correct choice
            },
            ...
          ]
        }
    """
    from .models import BankQuestion
    from django.http import JsonResponse
    from django.db.models import Q

    if not request.user.is_teacher and not request.user.is_admin:
        return JsonResponse({"error": "forbidden"}, status=403)

    qs = BankQuestion.objects.filter(
        owner=request.user, is_active=True,
    ).prefetch_related("choices")

    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(text__icontains=q) | Q(tags__icontains=q))

    qs = qs.order_by("-updated_at")[:200]  # cap at 200 for safety

    questions = []
    for bq in qs:
        correct = bq.choices.filter(is_correct=True).first()
        questions.append({
            "id": bq.pk,
            "text": bq.text,
            "points": bq.points,
            "tags": bq.tags,
            "choices_count": bq.choices.count(),
            "correct": correct.text if correct else "",
        })

    return JsonResponse({"questions": questions})



@login_required
def bank_add_to_quiz(request, pk):
    """
    Bulk-add selected bank questions to a quiz. POST-only.

    POST body:
        bank_question_ids: repeated int fields (one per selected question)

    All bank questions must belong to the current user. The quiz must
    belong to the current user (or user is admin).
    """
    from .models import BankQuestion
    from .services import bulk_copy_bank_to_quiz

    quiz = get_object_or_404(Quiz, pk=pk)
    if not _owns_or_admin(request.user, quiz):
        raise PermissionDenied

    if request.method != "POST":
        return redirect("quizzes:edit", pk=quiz.pk)

    ids = request.POST.getlist("bank_question_ids")
    if not ids:
        messages.warning(request, "No bank questions selected.")
        return redirect("quizzes:edit", pk=quiz.pk)

    # Convert to ints, filter to owned questions only
    try:
        ids = [int(i) for i in ids]
    except (ValueError, TypeError):
        messages.error(request, "Invalid selection.")
        return redirect("quizzes:edit", pk=quiz.pk)

    bank_questions = list(
        BankQuestion.objects.filter(pk__in=ids, owner=request.user, is_active=True)
    )
    if not bank_questions:
        messages.warning(request, "None of the selected bank questions were found or active.")
        return redirect("quizzes:edit", pk=quiz.pk)

    try:
        created = bulk_copy_bank_to_quiz(bank_questions, quiz, owner=request.user)
        messages.success(
            request,
            f"Added {len(created)} question{'s' if len(created) != 1 else ''} "
            f"from your bank.",
        )
    except Exception as e:
        messages.error(request, f"Failed to add questions: {e}")

    return redirect("quizzes:edit", pk=quiz.pk)


from django.views.decorators.http import require_POST

@login_required
@require_POST
def quiz_bulk_action(request):
    if not (request.user.is_teacher or request.user.is_admin):
        raise PermissionDenied
    
    action = request.POST.get("action")
    quiz_ids = request.POST.getlist("quiz_ids")
    
    qs = Quiz.objects.filter(id__in=quiz_ids)
    if not request.user.is_admin:
        qs = qs.filter(owner=request.user)

    if action == "archive":
        qs.update(status=Quiz.Status.ARCHIVED)
        messages.success(request, f"{qs.count()} quizzes archived.")
    elif action == "delete":
        qs.update(deleted_at=timezone.now())
        messages.success(request, f"{qs.count()} quizzes moved to trash.")
        
    return redirect("quizzes:list")

@login_required
def quiz_bulk_add_from_bank(request, pk):
    """
    Two-stage flow:
    - GET: show a picker with checkboxes for every bank question this teacher owns.
    - POST: copy the selected bank questions into the quiz.
    """
    from .models import BankQuestion
    from .forms import BulkAddFromBankForm
    from .services import bulk_copy_bank_to_quiz

    quiz = get_object_or_404(Quiz, pk=pk)
    if not _owns_or_admin(request.user, quiz):
        raise PermissionDenied

    # Load the teacher's active bank questions (only their own)
    bank_qs = BankQuestion.objects.filter(
        owner=request.user, is_active=True,
    ).prefetch_related("choices").order_by("-updated_at")

    # Optional search / tag filters (reuse the same UX as the bank page)
    q = request.GET.get("q", "").strip()
    if q:
        from django.db.models import Q
        bank_qs = bank_qs.filter(
            Q(text__icontains=q) | Q(tags__icontains=q) | Q(explanation__icontains=q)
        )
    tag = request.GET.get("tag", "").strip()
    if tag:
        bank_qs = bank_qs.filter(tags__icontains=tag)

    if request.method == "POST":
        form = BulkAddFromBankForm(request.POST, bank_questions=bank_qs)
        if form.is_valid():
            selected_ids = form.cleaned_data["selected"]
            # Fetch the actual BankQuestion instances in the order selected
            # (the form preserves order from POST, but we filter by ownership to be safe)
            bank_questions = list(
                BankQuestion.objects.filter(
                    pk__in=selected_ids,
                    owner=request.user,
                    is_active=True,
                )
            )

            if not bank_questions:
                messages.warning(request, "None of the selected questions are valid.")
                return redirect("quizzes:bulk_add_from_bank", pk=quiz.pk)

            try:
                created = bulk_copy_bank_to_quiz(bank_questions, quiz, owner=request.user)
                messages.success(
                    request,
                    f"Added {len(created)} question{'s' if len(created) != 1 else ''} "
                    f"from your bank to this quiz."
                )
                return redirect("quizzes:edit", pk=quiz.pk)
            except ValueError as e:
                messages.error(request, str(e))
                # fall through to re-render the picker with the error shown
    else:
        form = BulkAddFromBankForm(bank_questions=bank_qs)

    return render(request, "teacher/bank_picker_final.html", {
        "quiz": quiz,
        "form": form,
        "bank_count": bank_qs.count(),
        "q": q,
        "tag": tag,
    })