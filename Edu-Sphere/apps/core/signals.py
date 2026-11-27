"""Signals that keep a tamper-evident trail of critical record changes."""

from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import AuditLog


@receiver(post_save, sender="users.User")
def log_user_creation(sender, instance, created, **kwargs):
    if created:
        AuditLog.record(
            "CREATE",
            f"User account created: {instance.email} ({instance.role})",
            actor=instance,
            target=instance,
        )
