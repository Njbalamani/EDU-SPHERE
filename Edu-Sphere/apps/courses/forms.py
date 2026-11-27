from django import forms
from django.core.exceptions import ValidationError
from django.forms import inlineformset_factory

from .models import Course, CourseModule, Lesson, LessonAttachment, VIDEO_EXTENSIONS, DOCUMENT_EXTENSIONS
from .video import validate_upload


class StyledFormMixin:
    def apply_styles(self):
        for field in self.fields.values():
            css = field.widget.attrs.get("class", "")
            field.widget.attrs["class"] = f"{css} form-control".strip()


class CourseForm(StyledFormMixin, forms.ModelForm):
    tags_text = forms.CharField(required=False, label="Tags (comma separated)")

    class Meta:
        model = Course
        fields = (
            "title", "slug", "description", "category", "level", "language", "duration_hours",
            "thumbnail", "status", "featured",
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.apply_styles()
        self.fields["slug"].required = False
        if self.instance and self.instance.pk:
            self.fields["tags_text"].initial = ", ".join(self.instance.tags or [])

    def clean_thumbnail(self):
        image = self.cleaned_data.get("thumbnail")
        if image and not image.name.lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".gif")):
            raise ValidationError("Please upload a PNG, JPG, WEBP or GIF image.")
        return image

    def save(self, commit=True):
        course = super().save(commit=False)
        course.tags = [tag.strip() for tag in self.cleaned_data.get("tags_text", "").split(",") if tag.strip()]
        if commit:
            course.save()
        return course


ModuleFormSet = inlineformset_factory(
    Course,
    CourseModule,
    fields=("title", "description", "order"),
    extra=2,
    can_delete=True,
    widgets={
        "title": forms.TextInput(attrs={"class": "form-control", "placeholder": "Module title"}),
        "description": forms.Textarea(attrs={"class": "form-control", "rows": 2, "placeholder": "Module description"}),
        "order": forms.NumberInput(attrs={"class": "form-control", "placeholder": "Order"}),
    },
)


class LessonForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Lesson
        fields = ("module", "title", "content", "video_url", "video_file", "duration_minutes", "order", "is_preview")
        widgets = {"content": forms.Textarea(attrs={"rows": 8})}

    def __init__(self, *args, course=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.apply_styles()
        if course:
            self.fields["module"].queryset = course.modules.all()

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get("video_file") and not cleaned.get("video_url"):
            raise ValidationError("Provide either a video URL or an uploaded video file.")
        video = cleaned.get("video_file")
        if video and not validate_upload(video.name, VIDEO_EXTENSIONS):
            raise ValidationError("Unsupported video format. Use MP4, WebM, OGG, MOV or M4V.")
        if video and video.size > 500 * 1024 * 1024:
            raise ValidationError("Video files must be smaller than 500 MB.")
        return cleaned


class AttachmentForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = LessonAttachment
        fields = ("title", "file")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.apply_styles()

    def clean_file(self):
        document = self.cleaned_data["file"]
        if not validate_upload(document.name, DOCUMENT_EXTENSIONS):
            raise ValidationError("Only PDF, DOC, DOCX, PPT, PPTX, TXT and ZIP files are allowed.")
        if document.size > 25 * 1024 * 1024:
            raise ValidationError("Attachments must be smaller than 25 MB.")
        return document
