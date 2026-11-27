"""Assignments, file submissions, grading and feedback."""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.urls import reverse
from django.utils import timezone

from apps.core.models import TimeStampedModel


def submission_upload_path(instance, filename):
    return f"protected/submissions/{instance.assignment_id}/{instance.student_id}/{filename}"


def assignment_attachment_path(instance, filename):
    return f"protected/assignments/{instance.id or 'new'}/{filename}"


class Assignment(TimeStampedModel):
    STATUS_DRAFT = "draft"
    STATUS_PUBLISHED = "published"
    STATUS_CHOICES = [(STATUS_DRAFT, "Draft"), (STATUS_PUBLISHED, "Published")]

    course = models.ForeignKey("courses.Course", on_delete=models.CASCADE, related_name="assignments")
    module = models.ForeignKey("courses.CourseModule", null=True, blank=True, on_delete=models.SET_NULL, related_name="assignments")
    lesson = models.ForeignKey("courses.Lesson", null=True, blank=True, on_delete=models.SET_NULL, related_name="assignments")
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    instructions = models.TextField(blank=True)
    due_date = models.DateTimeField(db_index=True)
    max_points = models.DecimalField(max_digits=6, decimal_places=2, default=100)
    max_file_size_mb = models.PositiveIntegerField(default=10)
    allowed_extensions = models.JSONField(default=list)
    attachment = models.FileField(upload_to=assignment_attachment_path, blank=True, null=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="created_assignments")
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_DRAFT)

    class Meta:
        ordering = ["due_date"]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("assignment-detail", kwargs={"pk": self.pk})

    @property
    def is_open(self):
        return self.status == self.STATUS_PUBLISHED and timezone.now() <= self.due_date

    @property
    def is_past_due(self):
        return timezone.now() > self.due_date

    def clean(self):
        if self.module_id and self.module.course_id != self.course_id:
            raise ValidationError("The selected module does not belong to this course.")
        if self.lesson_id and self.lesson.module.course_id != self.course_id:
            raise ValidationError("The selected lesson does not belong to this course.")


class Submission(TimeStampedModel):
    STATUS_SUBMITTED = "submitted"
    STATUS_GRADED = "graded"
    STATUS_LATE = "late"
    STATUS_RETURNED = "returned"
    STATUS_CHOICES = [
        (STATUS_SUBMITTED, "Submitted"),
        (STATUS_GRADED, "Graded"),
        (STATUS_LATE, "Late"),
        (STATUS_RETURNED, "Returned"),
    ]

    assignment = models.ForeignKey(Assignment, on_delete=models.CASCADE, related_name="submissions")
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="submissions")
    file = models.FileField(upload_to=submission_upload_path, blank=True, null=True)
    text_answer = models.TextField(blank=True)
    submitted_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_SUBMITTED, db_index=True)
    grade = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    feedback = models.TextField(blank=True)
    graded_at = models.DateTimeField(null=True, blank=True)
    graded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="graded_submissions"
    )

    class Meta:
        unique_together = ("assignment", "student")
        ordering = ["-submitted_at"]

    def __str__(self):
        return f"{self.student.email} - {self.assignment.title}"

    @property
    def is_late(self):
        return self.submitted_at > self.assignment.due_date

    @property
    def percentage(self):
        if self.grade is None:
            return None
        maximum = self.assignment.max_points or 100
        return round(float(self.grade) * 100 / float(maximum), 1)
