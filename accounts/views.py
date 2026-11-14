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