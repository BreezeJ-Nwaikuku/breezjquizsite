import secrets

from django import forms
from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.forms import UserCreationForm
from django.utils import timezone

from .models import StudentAccessToken, User


class CustomUserCreationForm(UserCreationForm):
    """
    Admin add-user form:
      - If role == STUDENT, password fields are hidden and NOT required.
        A random unusable password is set; the student logs in by reg number.
      - If role == TEACHER/ADMIN, password is required (normal flow).
    """
    password1 = forms.CharField(
        label="Password", required=False, widget=forms.PasswordInput,
        help_text="Required for teachers and administrators. Optional for students.",
    )
    password2 = forms.CharField(
        label="Password confirmation", required=False, widget=forms.PasswordInput,
    )

    class Meta:
        model = User
        fields = ("username", "reg_number", "first_name", "last_name", "email",
                  "role", "is_active", "is_staff", "is_superuser")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["reg_number"].required = False

    def clean(self):
        data = super().clean()
        role = data.get("role")
        pw1 = data.get("password1")
        pw2 = data.get("password2")

        if role == User.Role.STUDENT:
            # Students log in by reg number; password not required.
            if not data.get("reg_number"):
                self.add_error("reg_number", "Registration number is required for students.")
            # Ignore any password typed for a student.
            data["password1"] = data["password2"] = None
        else:
            if not pw1:
                self.add_error("password1", "Password is required for teachers and administrators.")
            elif pw1 != pw2:
                self.add_error("password2", "Passwords do not match.")
        return data

    def save(self, commit=True):
        user = super().save(commit=False)
        role = self.cleaned_data.get("role")
        pw1 = self.cleaned_data.get("password1")
        if role == User.Role.STUDENT:
            user.set_unusable_password()
        else:
            user.set_password(pw1)
        if commit:
            user.save()
            self.save_m2m()
        return user


class StudentAccessTokenInline(admin.TabularInline):
    model = StudentAccessToken
    extra = 0
    fields = ("id", "expires_at", "revoked_at", "last_used_at", "created_at")
    readonly_fields = ("id", "last_used_at", "created_at")
    can_delete = True


@admin.register(User)
class CustomUserAdmin(BaseUserAdmin):
    add_form = CustomUserCreationForm
    form = CustomUserCreationForm

    list_display = ("username", "reg_number", "role", "first_name", "last_name",
                    "is_active", "is_staff", "is_superuser")
    list_filter = ("role", "is_active", "is_staff", "is_superuser")
    search_fields = ("username", "reg_number", "first_name", "last_name", "email")

    fieldsets = BaseUserAdmin.fieldsets + (
        ("School profile", {"fields": ("role", "reg_number", "created_by_admin")}),
    )
    add_fieldsets = (
        (None, {"fields": ("username", "role")}),
        ("Student info (if student)", {"fields": ("reg_number",)}),
        ("Personal info", {"fields": ("first_name", "last_name", "email")}),
        ("Password (teachers/admins only)", {"fields": ("password1", "password2"),
                                              "description": "Leave blank for students."}),
        ("Permissions", {"fields": ("is_active", "is_staff", "is_superuser")}),
    )

    inlines = [StudentAccessTokenInline]
    actions = ["deactivate_users", "generate_access_tokens"]

    @admin.action(description="Deactivate selected users")
    def deactivate_users(self, request, queryset):
        n = queryset.update(is_active=False)
        self.message_user(request, f"{n} user(s) deactivated.", level=messages.WARNING)

    @admin.action(description="Generate a fresh login link for each selected student")
    def generate_access_tokens(self, request, queryset):
        created = 0
        for user in queryset.filter(role=User.Role.STUDENT):
            StudentAccessToken.objects.create(student=user)
            created += 1
        self.message_user(request, f"{created} access link(s) generated.", level=messages.SUCCESS)


@admin.register(StudentAccessToken)
class StudentAccessTokenAdmin(admin.ModelAdmin):
    list_display = ("student", "id", "created_at", "expires_at", "revoked_at", "last_used_at")
    list_filter = ("revoked_at",)
    search_fields = ("student__reg_number", "student__username")
    readonly_fields = ("id", "created_at", "last_used_at")
    actions = ["revoke_tokens"]

    @admin.action(description="Revoke selected tokens")
    def revoke_tokens(self, request, queryset):
        n = queryset.update(revoked_at=timezone.now())
        self.message_user(request, f"{n} token(s) revoked.", level=messages.WARNING)