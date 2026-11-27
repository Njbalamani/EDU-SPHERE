"""Courses, modules, lessons, enrollments and lesson-level progress."""

import os
import uuid

from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils.text import slugify

from apps.core.models import TimeStampedModel

VIDEO_EXTENSIONS = {".mp4", ".webm", ".ogg", ".mov", ".m4v"}
DOCUMENT_EXTENSIONS = {".pdf", ".doc", ".docx", ".ppt", ".pptx", ".txt", ".zip"}


def course_thumbnail_path(instance, filename):
    ext = os.path.splitext(filename)[1].lower()
    return f"courses/{instance.slug or 'draft'}/{uuid.uuid4().hex}{ext}"


def lesson_video_path(instance, filename):
    ext = os.path.splitext(filename)[1].lower()
    return f"protected/videos/{uuid.uuid4().hex}{ext}"


def lesson_attachment_path(instance, filename):
    ext = os.path.splitext(filename)[1].lower()
    return f"protected/attachments/{uuid.uuid4().hex}{ext}"


class Course(TimeStampedModel):
    STATUS_DRAFT = "draft"
    STATUS_PUBLISHED = "published"
    STATUS_ARCHIVED = "archived"
    STATUS_CHOICES = [
        (STATUS_DRAFT, "Draft"),
        (STATUS_PUBLISHED, "Published"),
        (STATUS_ARCHIVED, "Archived"),
    ]
    LEVEL_CHOICES = [("beginner", "Beginner"), ("intermediate", "Intermediate"), ("advanced", "Advanced")]

    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True)
    description = models.TextField()
    instructor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="owned_courses"
    )
    assistant_instructors = models.ManyToManyField(
        settings.AUTH_USER_MODEL, blank=True, related_name="assisted_courses"
    )
    category = models.CharField(max_length=100, default="General")
    level = models.CharField(max_length=16, choices=LEVEL_CHOICES, default="beginner")
    language = models.CharField(max_length=40, default="English")
    duration_hours = models.PositiveIntegerField(default=0)
    thumbnail = models.ImageField(upload_to=course_thumbnail_path, blank=True, null=True)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_DRAFT, db_index=True)
    featured = models.BooleanField(default=False)
    tags = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "category"])]

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.title) or f"course-{uuid.uuid4().hex[:8]}"
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("course-detail", kwargs={"slug": self.slug})

    @property
    def is_published(self):
        return self.status == self.STATUS_PUBLISHED

    @property
    def lesson_count(self):
        return Lesson.objects.filter(module__course=self).count()

    @property
    def enrolled_count(self):
        return self.enrollments.filter(status="active").count()

    @property
    def total_duration_minutes(self):
        return Lesson.objects.filter(module__course=self).aggregate(total=models.Sum("duration_minutes"))["total"] or 0

    def can_manage(self, user):
        if not user or not user.is_authenticated:
            return False
        if user.is_superuser or getattr(user, "role", None) == "admin":
            return True
        return self.instructor_id == user.pk or self.assistant_instructors.filter(pk=user.pk).exists()


class CourseModule(TimeStampedModel):
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="modules")
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order", "created_at"]

    def __str__(self):
        return f"{self.course.title} / {self.title}"


class Lesson(TimeStampedModel):
    module = models.ForeignKey(CourseModule, on_delete=models.CASCADE, related_name="lessons")
    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220)
    content = models.TextField(blank=True)
    video_url = models.URLField(blank=True, help_text="Authorized YouTube/Vimeo/direct video URL.")
    video_file = models.FileField(upload_to=lesson_video_path, blank=True, null=True)
    duration_minutes = models.PositiveIntegerField(default=0)
    order = models.PositiveIntegerField(default=0)
    is_preview = models.BooleanField(default=False)

    class Meta:
        ordering = ["module__order", "order", "created_at"]
        unique_together = ("module", "slug")

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        self.slug = slugify(self.slug or self.title) or f"lesson-{uuid.uuid4().hex[:8]}"
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse(
            "lesson-view",
            kwargs={"slug": self.module.course.slug, "lesson_slug": self.slug, "lesson_id": self.pk},
        )

    @property
    def course(self):
        return self.module.course

    @property
    def embed_url(self):
        if "youtube.com" in self.video_url and "embed" not in self.video_url:
            return self.video_url.replace("watch?v=", "embed/")
        if "youtu.be/" in self.video_url:
            return self.video_url.replace("youtu.be/", "www.youtube.com/embed/")
        return self.video_url

    @property
    def has_video(self):
        return bool(self.video_file or self.video_url)


class LessonAttachment(models.Model):
    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name="attachments")
    title = models.CharField(max_length=160)
    file = models.FileField(upload_to=lesson_attachment_path)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["uploaded_at"]

    def __str__(self):
        return self.title


class Enrollment(TimeStampedModel):
    STATUS_ACTIVE = "active"
    STATUS_COMPLETED = "completed"
    STATUS_DROPPED = "dropped"
    STATUS_CHOICES = [
        (STATUS_ACTIVE, "Active"),
        (STATUS_COMPLETED, "Completed"),
        (STATUS_DROPPED, "Dropped"),
    ]

    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="enrollments")
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="enrollments")
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_ACTIVE, db_index=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = ("student", "course")
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.student.email} -> {self.course.title}"

    @property
    def progress_percent(self):
        total = Lesson.objects.filter(module__course=self.course).count()
        if not total:
            return 0
        done = LessonProgress.objects.filter(enrollment=self, completed=True).count()
        return round(done * 100 / total)


class LessonProgress(TimeStampedModel):
    enrollment = models.ForeignKey(Enrollment, on_delete=models.CASCADE, related_name="progress_records")
    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name="progress_records")
    completed = models.BooleanField(default=False)
    watched_seconds = models.PositiveIntegerField(default=0)
    last_position = models.PositiveIntegerField(default=0)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = ("enrollment", "lesson")
        ordering = ["-updated_at"]

    def __str__(self):
        return f"{self.enrollment.student.email}: {self.lesson.title}"

    def mark_complete(self, position=None):
        from django.utils import timezone

        if not self.completed:
            self.completed = True
            self.completed_at = timezone.now()
        if position is not None:
            self.last_position = position
        self.save()
        return self
