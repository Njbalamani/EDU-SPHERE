"""Shared abstract models and the platform audit trail."""

from django.contrib.contenttypes.fields import GenericForeignKey
from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.db import models


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class AuditLog(models.Model):
    ACTION_CHOICES = [
        ("CREATE", "Create"),
        ("UPDATE", "Update"),
        ("DELETE", "Delete"),
        ("LOGIN", "Login"),
        ("LOGOUT", "Logout"),
        ("GRADE", "Grade"),
        ("SUBMIT", "Submit"),
        ("EXAM", "Exam"),
        ("CERTIFICATE", "Certificate"),
        ("ENROLL", "Enroll"),
        ("ACCESS_DENIED", "Access denied"),
        ("SYSTEM", "System"),
    ]

    actor = models.ForeignKey(
        "users.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="audit_logs"
    )
    action = models.CharField(max_length=20, choices=ACTION_CHOICES, default="SYSTEM", db_index=True)
    content_type = models.ForeignKey(ContentType, null=True, blank=True, on_delete=models.SET_NULL)
    object_id = models.CharField(max_length=64, blank=True)
    target = GenericForeignKey("content_type", "object_id")
    summary = models.CharField(max_length=300)
    details = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["action", "created_at"])]

    def __str__(self):
        return f"{self.action} - {self.summary}"

    @classmethod
    def record(cls, action, summary, actor=None, target=None, request=None, **details):
        entry = cls(action=action, summary=summary[:300], actor=actor, details=details)
        if target is not None:
            entry.content_type = ContentType.objects.get_for_model(target)
            entry.object_id = str(target.pk)
        if request is not None:
            forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "") if settings.SECURE_PROXY_SSL_HEADER else ""
            entry.ip_address = (forwarded.split(",")[0].strip() or request.META.get("REMOTE_ADDR") or None)
            if actor is None and getattr(request, "user", None) and request.user.is_authenticated:
                entry.actor = request.user
        entry.save()
        return entry
