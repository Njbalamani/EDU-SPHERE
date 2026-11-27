"""Quizzes, questions, timed attempts and automatically evaluated results."""

from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone

from apps.core.models import TimeStampedModel


class Quiz(TimeStampedModel):
    course = models.ForeignKey("courses.Course", on_delete=models.CASCADE, related_name="quizzes")
    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True)
    description = models.TextField(blank=True)
    duration_minutes = models.PositiveIntegerField(default=20)
    passing_score = models.PositiveIntegerField(default=60)
    max_attempts = models.PositiveIntegerField(default=3)
    randomize_questions = models.BooleanField(default=False)
    show_answers = models.BooleanField(default=True)
    is_published = models.BooleanField(default=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="created_quizzes")

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        from django.utils.text import slugify

        if not self.slug:
            self.slug = slugify(self.title) or f"quiz-{self.pk or timezone.now().timestamp():.0f}"
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("quiz-detail", kwargs={"pk": self.pk})

    @property
    def question_count(self):
        return self.questions.count()

    @property
    def total_points(self):
        return self.questions.aggregate(total=models.Sum("points"))["total"] or 0


class Question(TimeStampedModel):
    DIFFICULTY_CHOICES = [("easy", "Easy"), ("medium", "Medium"), ("hard", "Hard")]
    LABELS = ["A", "B", "C", "D", "E", "F"]

    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name="questions")
    text = models.TextField()
    options = models.JSONField(default=list)
    correct_index = models.PositiveSmallIntegerField(default=0)
    explanation = models.TextField(blank=True)
    topic = models.CharField(max_length=120, default="General")
    difficulty = models.CharField(max_length=16, choices=DIFFICULTY_CHOICES, default="medium")
    points = models.PositiveIntegerField(default=1)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order", "created_at"]

    def __str__(self):
        return f"{self.text[:80]}"

    def is_correct(self, answer):
        if answer is None or answer == "":
            return False
        return str(answer).upper() == self.LABELS[self.correct_index]

    def clean(self):
        from django.core.exceptions import ValidationError

        if not 2 <= len(self.options) <= len(self.LABELS):
            raise ValidationError("A question needs between 2 and 6 options.")
        if not 0 <= self.correct_index < len(self.options):
            raise ValidationError("The correct option index is outside the available options.")


class ExamAttempt(TimeStampedModel):
    STATUS_IN_PROGRESS = "in_progress"
    STATUS_SUBMITTED = "submitted"
    STATUS_EXPIRED = "expired"
    STATUS_CHOICES = [
        (STATUS_IN_PROGRESS, "In progress"),
        (STATUS_SUBMITTED, "Submitted"),
        (STATUS_EXPIRED, "Expired"),
    ]

    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name="attempts")
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="exam_attempts")
    started_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    submitted_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_IN_PROGRESS, db_index=True)
    answers = models.JSONField(default=dict)
    question_order = models.JSONField(default=list)

    class Meta:
        ordering = ["-started_at"]

    def __str__(self):
        return f"{self.student.email} - {self.quiz.title}"

    @property
    def time_remaining_seconds(self):
        return max(0, int((self.expires_at - timezone.now()).total_seconds()))

    @property
    def is_active(self):
        return self.status == self.STATUS_IN_PROGRESS and timezone.now() < self.expires_at


class ExamResult(models.Model):
    attempt = models.OneToOneField(ExamAttempt, on_delete=models.CASCADE, related_name="result")
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name="results")
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="exam_results")
    score = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    max_score = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    passed = models.BooleanField(default=False)
    correct_count = models.PositiveIntegerField(default=0)
    wrong_count = models.PositiveIntegerField(default=0)
    unanswered_count = models.PositiveIntegerField(default=0)
    details = models.JSONField(default=list)
    evaluated_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-evaluated_at"]
        indexes = [models.Index(fields=["student", "passed"])]

    def __str__(self):
        return f"{self.student.email}: {self.score}/{self.max_score} on {self.quiz.title}"
