from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render

from .models import Quiz
from .import_questions import parse_csv, create_questions


def _owns_or_admin(user, quiz):
    return user.is_admin or quiz.owner_id == user.id


@login_required
def import_questions_view(request, quiz_pk):
    quiz = get_object_or_404(Quiz, pk=quiz_pk)
    if not _owns_or_admin(request.user, quiz):
        raise PermissionDenied

    rows = None
    error = None

    if request.method == "POST":
        upload = request.FILES.get("csv_file")
        if not upload:
            error = "No file uploaded."
        else:
            try:
                rows = parse_csv(upload.read())
            except ValueError as e:
                error = str(e)

            # If the file was parsed AND the user unchecked "Preview only",
            # actually create the questions.
            if rows is not None and request.POST.get("dry_run") != "on":
                created = create_questions(quiz, rows)
                messages.success(
                    request,
                    f"{created} question(s) imported into '{quiz.title}'.",
                )
                return redirect("quizzes:edit", pk=quiz.pk)

    ready_count = sum(1 for r in rows if r.status == "ok") if rows else 0
    invalid_count = sum(1 for r in rows if r.status == "invalid") if rows else 0
    skipped_count = sum(1 for r in rows if r.status == "skipped") if rows else 0

    return render(request, "teacher/import_questions.html", {
        "quiz": quiz,
        "rows": rows,
        "error": error,
        "ready_count": ready_count,
        "invalid_count": invalid_count,
        "skipped_count": skipped_count,
        "preview": request.POST.get("dry_run") == "on",
    })