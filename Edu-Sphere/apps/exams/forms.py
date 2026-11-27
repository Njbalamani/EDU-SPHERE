from django import forms
from django.core.exceptions import ValidationError

from apps.courses.models import Course
from .models import Quiz
from .services import questions_to_text


class StyledFormMixin:
    def apply_styles(self):
        for field in self.fields.values():
            css = field.widget.attrs.get("class", "")
            field.widget.attrs["class"] = f"{css} form-control".strip()


class QuizForm(StyledFormMixin, forms.ModelForm):
    questions_text = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 14, "placeholder": "What is ...? | A) ... | B) ... | C) ... | D) ... | ANSWER: B | TOPIC: Algebra"}),
        help_text="One question per line. Use | between fields and specify ANSWER, TOPIC, POINTS and EXPLANATION.",
    )

    class Meta:
        model = Quiz
        fields = (
            "course", "title", "description", "duration_minutes", "passing_score", "max_attempts",
            "randomize_questions", "show_answers", "is_published",
        )

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.apply_styles()
        if user:
            if user.is_superuser or getattr(user, "role", None) == "admin":
                self.fields["course"].queryset = Course.objects.all()
            else:
                self.fields["course"].queryset = Course.objects.filter(instructor=user) | Course.objects.filter(
                    assistant_instructors=user
                )
        if self.instance and self.instance.pk:
            self.fields["questions_text"].initial = questions_to_text(self.instance)

    def clean_passing_score(self):
        value = self.cleaned_data["passing_score"]
        if not 0 <= value <= 100:
            raise ValidationError("Passing score must be between 0 and 100 percent.")
        return value

    def clean_duration_minutes(self):
        value = self.cleaned_data["duration_minutes"]
        if value < 1:
            raise ValidationError("Examinations must last at least one minute.")
        return value
