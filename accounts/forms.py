from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm

User = get_user_model()


class RegNumberLoginForm(forms.Form):
    """The only login form students use. Teacher/admin use the standard one."""
    reg_number = forms.CharField(
        label="Registration number",
        max_length=32,
        widget=forms.TextInput(attrs={
            "autofocus": True,
            "autocomplete": "off",
            "inputmode": "text",
            "placeholder": "e.g. CSC/2023/0451",
        }),
    )

    def clean_reg_number(self):
        raw = self.cleaned_data["reg_number"].strip()
        try:
            user = User.objects.get(reg_number__iexact=raw, role=User.Role.STUDENT)
        except User.DoesNotExist:
            raise forms.ValidationError("No student with that registration number.")
        if not user.is_active:
            raise forms.ValidationError("This account has been deactivated. Contact your teacher.")
        self.user = user
        return raw


class TeacherAdminLoginForm(AuthenticationForm):
    username = forms.CharField(widget=forms.TextInput(attrs={"autofocus": True}))
    password = forms.CharField(widget=forms.PasswordInput)


class AdminStudentCreateForm(forms.ModelForm):
    password = forms.CharField(
        required=False, widget=forms.PasswordInput,
        help_text="Optional. Only used by teachers/admin. Students log in by reg number.",
    )

    class Meta:
        model = User
        fields = ("reg_number", "first_name", "last_name", "is_active")

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = User.Role.STUDENT
        user.username = self.cleaned_data["reg_number"].replace("/", "_").replace(" ", "_").lower()
        if self.cleaned_data.get("password"):
            user.set_password(self.cleaned_data["password"])
        else:
            user.set_unusable_password()
        if commit:
            user.save()
        return user
    


class CsvUploadForm(forms.Form):
    """Admin-only: upload a CSV to create students in bulk."""
    csv_file = forms.FileField(
        label="CSV file",
        help_text="Columns: reg_number, first_name, last_name. First row is header.",
        widget=forms.FileInput(attrs={"accept": ".csv,text/csv"}),
    )
    dry_run = forms.BooleanField(
        label="Preview only (don't create anything)",
        required=False, initial=True,
        help_text="Uncheck to actually import. Highly recommended to preview first.",
    )


import csv
import io
from django import forms
from .models import User, StudentAccessToken

class BulkStudentUploadForm(forms.Form):
    csv_file = forms.FileField(help_text="CSV format: reg_number,first_name,last_name")

    def save(self):
        data = self.cleaned_data['csv_file'].read().decode('utf-8')
        reader = csv.DictReader(io.StringIO(data))
        created = 0
        for row in reader:
            reg = row.get('reg_number', '').strip()
            if not reg: continue
            
            user, created_flag = User.objects.get_or_create(
                reg_number=reg,
                defaults={
                    'username': reg.replace('/', '_').lower(),
                    'first_name': row.get('first_name', ''),
                    'last_name': row.get('last_name', ''),
                    'role': User.Role.STUDENT,
                    'created_by_admin': True
                }
            )
            if created_flag:
                user.set_unusable_password()
                user.save()
                StudentAccessToken.objects.create(student=user)
                created += 1
        return created