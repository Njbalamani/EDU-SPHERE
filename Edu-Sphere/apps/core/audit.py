"""Convenience wrapper for writing structured audit entries."""

from .models import AuditLog


def log_action(action, summary, actor=None, target=None, request=None, **details):
    return AuditLog.record(
        action=action, summary=summary, actor=actor, target=target, request=request, **details
    )
