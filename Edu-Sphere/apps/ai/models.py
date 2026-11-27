"""Personalized learning recommendations and AI conversation history."""

from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel


class LearningRecommendation(TimeStampedModel):
    KIND_CHOICES = [
        ("review", "Revision topic"),
        ("practice", "Practice questions"),
        ("resource", "Recommended course"),
        ("path", "Learning path"),
        ("assignment", "Assignment improvement"),
    ]

    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="recommendations")
    kind = models.CharField(max_length=20, choices=KIND_CHOICES, db_index=True)
    topic = models.CharField(max_length=200)
    title = models.CharField(max_length=220)
    description = models.TextField()
    reason = models.TextField(blank=True)
    score = models.FloatField(default=0)
    priority = models.PositiveIntegerField(default=3)
    resource_url = models.CharField(max_length=500, blank=True)
    course = models.ForeignKey("courses.Course", null=True, blank=True, on_delete=models.SET_NULL, related_name="recommendations")
    is_dismissed = models.BooleanField(default=False)
    is_completed = models.BooleanField(default=False)

    class Meta:
        ordering = ["priority", "-score", "-created_at"]
        indexes = [models.Index(fields=["student", "kind"])]

    def __str__(self):
        return f"{self.get_kind_display()}: {self.title}"


class AIInteraction(TimeStampedModel):
    INTENT_CHOICES = [
        ("explain", "Explain"),
        ("practice", "Practice"),
        ("resource", "Resource"),
        ("revision", "Revision"),
        ("path", "Learning path"),
        ("general", "General"),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="ai_interactions")
    prompt = models.TextField()
    response = models.TextField()
    intent = models.CharField(max_length=20, choices=INTENT_CHOICES, default="general")
    payload = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user.email}: {self.prompt[:60]}"
