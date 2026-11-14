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


class AssignmentForm(forms.ModelForm):
    class Meta:
        model = Assignment
        fields = ["classroom", "student"]

    def clean(self):
        data = super().clean()
        if bool(data.get("classroom")) == bool(data.get("student")):
            raise forms.ValidationError("Choose either a classroom OR a student, not both/neither.")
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