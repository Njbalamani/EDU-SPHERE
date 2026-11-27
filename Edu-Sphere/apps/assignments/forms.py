from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.courses.models import Course
from .models import Assignment, Submission


class StyledFormMixin:
    def apply_styles(self):
        for field in self.fields.values():
            css = field.widget.attrs.get("class", "")
            field.widget.attrs["class"] = f"{css} form-control".strip()


class AssignmentForm(StyledFormMixin, forms.ModelForm):
    extensions_text = forms.CharField(
        required=False,
        label="Allowed file extensions",
        help_text="Comma separated, e.g. pdf, docx, zip",
    )

    class Meta:
        model = Assignment
        fields = (
            "course", "module", "lesson", "title", "description", "instructions", "due_date",
            "max_points", "max_file_size_mb", "attachment", "status",
        )
        widgets = {"due_date": forms.DateTimeInput(attrs={"type": "datetime-local"})}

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
            self.fields["extensions_text"].initial = ", ".join(self.instance.allowed_extensions)

    def clean_due_date(self):
        value = self.cleaned_data["due_date"]
        if value and value <= timezone.now() and self.instance.status != Assignment.STATUS_PUBLISHED:
            raise ValidationError("Choose a future deadline.")
        return value

    def save(self, commit=True):
        assignment = super().save(commit=False)
        raw = self.cleaned_data.get("extensions_text", "")
        assignment.allowed_extensions = [
            "." + ext.strip().lstrip(".").lower() for ext in raw.split(",") if ext.strip()
        ] or [".pdf", ".docx", ".zip"]
        if commit:
            assignment.save()
        return assignment


class SubmissionForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Submission
        fields = ("file", "text_answer")
        widgets = {"text_answer": forms.Textarea(attrs={"rows": 6, "placeholder": "Write your answer here..."})}

    def __init__(self, *args, assignment=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.apply_styles()
        self.assignment = assignment
        self.fields["file"].required = False

    def clean(self):
        cleaned = super().clean()
        document = cleaned.get("file")
        if document:
            allowed = self.assignment.allowed_extensions or [".pdf", ".docx", ".zip"]
            extension = "." + document.name.rsplit(".", 1)[-1].lower() if "." in document.name else ""
            if extension not in allowed:
                raise ValidationError(f"Allowed file types: {', '.join(allowed)}")
            limit = self.assignment.max_file_size_mb * 1024 * 1024
            if document.size > limit:
                raise ValidationError(f"Files must be smaller than {self.assignment.max_file_size_mb} MB.")
        if not document and not (cleaned.get("text_answer") or "").strip():
            raise ValidationError("Attach a file or write an answer before submitting.")
        return cleaned


class GradeForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Submission
        fields = ("grade", "feedback")
        widgets = {"feedback": forms.Textarea(attrs={"rows": 5, "placeholder": "Constructive feedback for the student..."})}

    def __init__(self, *args, maximum=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.apply_styles()
        self.maximum = maximum
        self.fields["grade"].min_value = 0

    def clean_grade(self):
        value = self.cleaned_data["grade"]
        if value is not None and self.maximum is not None and value > self.maximum:
            raise ValidationError(f"Grade cannot exceed {self.maximum} points.")
        if value is not None and value < 0:
            raise ValidationError("Grade cannot be negative.")
        return value
