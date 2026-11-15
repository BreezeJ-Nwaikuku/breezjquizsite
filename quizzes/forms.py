from django import forms
from django.forms import inlineformset_factory

from .models import Quiz, Question, Choice, Assignment


class QuizForm(forms.ModelForm):
    class Meta:
        model = Quiz
        fields = [
            "title", "instructions", "availability_start", "availability_end",
            "question_time_seconds", "attempt_limit", "passing_score_percent",
            "randomize_questions", "randomize_choices", "reveal_answers_after",
        ]
        widgets = {
            "availability_start": forms.DateTimeInput(
                attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
            "availability_end": forms.DateTimeInput(
                attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
            "reveal_answers_after": forms.DateTimeInput(
                attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
            "instructions": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for f in ("availability_start", "availability_end", "reveal_answers_after"):
            self.fields[f].input_formats = [
                "%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M",
            ]


class QuestionForm(forms.ModelForm):
    class Meta:
        model = Question
        fields = ("text", "points", "order", "explanation")
        widgets = {
            "text": forms.Textarea(attrs={"rows": 3}),
            "explanation": forms.Textarea(attrs={"rows": 2}),
        }


class ChoiceForm(forms.ModelForm):
    class Meta:
        model = Choice
        fields = ("text", "is_correct", "order")


ChoiceFormSet = inlineformset_factory(
    Question, Choice, form=ChoiceForm,
    extra=2, min_num=2, validate_min=True, can_delete=True,
)


class BulkAssignmentForm(forms.Form):
    """
    Assign a quiz to multiple classrooms and/or multiple students in one form.

    - `classrooms`: multi-select checkboxes of the teacher's classrooms.
    - `students`: multi-select checkboxes of all active students (searchable in template).

    At least one of the two must be non-empty.
    """
    classrooms = forms.ModelMultipleChoiceField(
        queryset=None,  # set in __init__
        required=False,
        widget=forms.CheckboxSelectMultiple,
        label="Classes",
    )
    students = forms.ModelMultipleChoiceField(
        queryset=None,  # set in __init__
        required=False,
        widget=forms.CheckboxSelectMultiple,
        label="Individual students",
    )
    # Scope students to only those in the teacher's classroom
    # from classrooms.models import ClassMembership
    # student_ids = ClassMembership.objects.filter(
    #     classroom__teacher=teacher,
    # ).values_list("student_id", flat=True).distinct()
    # self.fields["students"].queryset = User.objects.filter(
    #     id__in=student_ids, is_active=True,
    # ).order_by("reg_number", "username")
        

    def __init__(self, *args, teacher=None, **kwargs):
        super().__init__(*args, **kwargs)
        from classrooms.models import Classroom
        from accounts.models import User

        if teacher is not None:
            self.fields["classrooms"].queryset = Classroom.objects.filter(
                teacher=teacher, is_active=True,
            ).order_by("name")
            self.fields["students"].queryset = User.objects.filter(
                role=User.Role.STUDENT, is_active=True,
            ).order_by("reg_number", "username")
        else:
            self.fields["classrooms"].queryset = Classroom.objects.none()
            self.fields["students"].queryset = User.objects.none()

    def clean(self):
        data = super().clean()
        classrooms = data.get("classrooms") or []
        students = data.get("students") or []
        if not classrooms and not students:
            raise forms.ValidationError(
                "Select at least one classroom or one student."
            )
        return data


from .models import BankQuestion, BankChoice


class BankQuestionForm(forms.ModelForm):
    class Meta:
        model = BankQuestion
        fields = ("text", "explanation", "points", "tags", "is_active")
        widgets = {
            "text": forms.Textarea(attrs={"rows": 3, "placeholder": "Type the question…"}),
            "explanation": forms.Textarea(attrs={"rows": 2, "placeholder": "Optional — shown to students after they answer"}),
            "tags": forms.TextInput(attrs={"placeholder": "e.g. algebra, term-1, equations"}),
        }


class BankChoiceForm(forms.ModelForm):
    class Meta:
        model = BankChoice
        fields = ("text", "is_correct", "order")


BankChoiceFormSet = inlineformset_factory(
    BankQuestion,
    BankChoice,
    form=BankChoiceForm,
    extra=2,
    min_num=2,
    validate_min=True,
    can_delete=True,
)


class BulkAddFromBankForm(forms.Form):
    """Form with dynamically-populated checkboxes for bank questions."""
    selected = forms.MultipleChoiceField(
        widget=forms.CheckboxSelectMultiple,
        required=True,
        error_messages={
            "required": "Select at least one bank question.",
        },
    )

    def __init__(self, *args, bank_questions=None, **kwargs):
        super().__init__(*args, **kwargs)
        if bank_questions is not None:
            self.fields["selected"].choices = [
                (str(bq.pk), bq.text[:100]) for bq in bank_questions
            ]