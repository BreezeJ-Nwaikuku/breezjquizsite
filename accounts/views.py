from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, LogoutView
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.utils import timezone

from .forms import RegNumberLoginForm, TeacherAdminLoginForm
from .models import StudentAccessToken, User


class TeacherAdminLoginView(LoginView):
    form_class = TeacherAdminLoginForm
    template_name = "accounts/login.html"
    redirect_authenticated_user = True


class LogoutView(LogoutView):
    next_page = reverse_lazy("accounts:login")


def student_login(request):
    """Reg-number-only login for students."""
    if request.user.is_authenticated:
        return redirect("reports:dashboard")
    form = RegNumberLoginForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        login(request, form.user, backend="django.contrib.auth.backends.ModelBackend")
        return redirect("reports:dashboard")
    return render(request, "accounts/student_login.html", {"form": form})


def token_login(request, token):
    """
    Magic-link login. Opening /accounts/join/<uuid>/ logs the student in.
    Unknown/revoked/expired token → 404 (same response, so token probing is useless).
    """
    try:
        t = StudentAccessToken.objects.select_related("student").get(id=token)
    except (StudentAccessToken.DoesNotExist, ValueError):
        raise Http404
    if not t.is_valid() or not t.student.is_active:
        raise Http404
    StudentAccessToken.objects.filter(pk=t.pk).update(last_used_at=timezone.now())
    login(request, t.student, backend="django.contrib.auth.backends.ModelBackend")
    messages.success(request, "Welcome. You are signed in.")
    return redirect("reports:dashboard")


@login_required
def whoami(request):
    return render(request, "accounts/whoami.html", {"user": request.user})



import csv
import io

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import user_passes_test
from django.db import transaction
from django.shortcuts import redirect, render

from .forms import CsvUploadForm
from .models import User


@staff_member_required
@user_passes_test(lambda u: u.is_admin, login_url="/admin/login/")
def import_users_csv(request):
    """
    Admin-only: upload a CSV to create students in bulk.
    Preview first, then commit.
    """
    if request.method != "POST":
        return render(request, "accounts/import_csv.html", {"form": CsvUploadForm()})

    form = CsvUploadForm(request.POST, request.FILES)
    if not form.is_valid():
        return render(request, "accounts/import_csv.html", {"form": form})

    uploaded = form.cleaned_data["csv_file"]
    dry_run = form.cleaned_data["dry_run"]

    # Read the CSV
    try:
        text = uploaded.read().decode("utf-8-sig")
    except UnicodeDecodeError:
        messages.error(request, "CSV must be UTF-8. Save in Excel as 'CSV UTF-8' and retry.")
        return render(request, "accounts/import_csv.html", {"form": form})

    reader = csv.DictReader(io.StringIO(text))
    required = {"reg_number", "first_name", "last_name"}
    if not required.issubset({h.strip() for h in (reader.fieldnames or [])}):
        missing = required - set(reader.fieldnames or [])
        messages.error(request, f"CSV is missing required column(s): {', '.join(sorted(missing))}")
        return render(request, "accounts/import_csv.html", {"form": form})

    # Build rows
    rows = []
    seen_regs = set()
    for i, raw in enumerate(reader, start=2):  # start=2 because row 1 is header
        reg = (raw.get("reg_number") or "").strip()
        first = (raw.get("first_name") or "").strip()
        last = (raw.get("last_name") or "").strip()

        status = "ok"
        reason = ""

        if not reg:
            status, reason = "invalid", "missing reg_number"
        elif not first:
            status, reason = "invalid", "missing first_name"
        elif not last:
            status, reason = "invalid", "missing last_name"
        elif reg.lower() in seen_regs:
            status, reason = "invalid", "duplicate reg_number in this CSV"
        elif User.objects.filter(reg_number__iexact=reg).exists():
            status, reason = "skipped", "reg_number already exists in the database"

        seen_regs.add(reg.lower())

        rows.append({
            "line": i,
            "reg_number": reg,
            "first_name": first,
            "last_name": last,
            "status": status,
            "reason": reason,
        })

    # If preview only, show the table
    if dry_run:
        return render(request, "accounts/import_csv.html", {
            "form": form,
            "rows": rows,
            "ready_count": sum(1 for r in rows if r["status"] == "ok"),
            "skipped_count": sum(1 for r in rows if r["status"] == "skipped"),
            "invalid_count": sum(1 for r in rows if r["status"] == "invalid"),
            "preview": True,
            "csv_data": text,
        })

    # Commit — transaction, all-or-nothing
    try:
        created = 0
        with transaction.atomic():
            for r in rows:
                if r["status"] != "ok":
                    continue
                username = _reg_to_username(r["reg_number"])
                # Handle rare collision on derived username
                base = username
                n = 1
                while User.objects.filter(username=username).exists():
                    username = f"{base}_{n}"
                    n += 1

                user = User(
                    username=username,
                    reg_number=r["reg_number"],
                    first_name=r["first_name"],
                    last_name=r["last_name"],
                    role=User.Role.STUDENT,
                    is_active=True,
                    created_by_admin=True,
                )
                user.set_unusable_password()
                user.save()
                created += 1

        messages.success(
            request,
            f"Imported {created} student(s). Skipped {sum(1 for r in rows if r['status']=='skipped')} duplicate(s). "
            f"Rejected {sum(1 for r in rows if r['status']=='invalid')} invalid row(s).",
        )
        return redirect("admin:accounts_user_changelist")

    except Exception as e:
        messages.error(request, f"Import failed and was rolled back: {e}")
        return render(request, "accounts/import_csv.html", {"form": form, "rows": rows})


def _reg_to_username(reg_number: str) -> str:
    """
    Convert a reg number to a valid Django username.
    'CSC/2024/001' -> 'csc_2024_001'
    'REG-001'      -> 'reg_001'
    'Alice'        -> 'alice'
    """
    out = reg_number.strip().lower()
    out = "".join(c if (c.isalnum() or c in "_.-") else "_" for c in out)
    # Collapse multiple underscores
    while "__" in out:
        out = out.replace("__", "_")
    return out[:150] or f"user_{id(reg_number)}"


from django.contrib.admin.views.decorators import staff_member_required
from .forms import BulkStudentUploadForm

@staff_member_required
def bulk_import_students(request):
    if request.method == "POST":
        form = BulkStudentUploadForm(request.POST, request.FILES)
        if form.is_valid():
            count = form.save()
            messages.success(request, f"Successfully imported {count} students and generated login links.")
            return redirect("admin:accounts_user_changelist")
    else:
        form = BulkStudentUploadForm()
    return render(request, "accounts/bulk_import.html", {"form": form})