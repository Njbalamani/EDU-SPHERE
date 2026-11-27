"""Celery tasks for notification delivery and scheduled reminders."""

from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone

from apps.assignments.models import Assignment
from apps.users.models import User
from .models import Notification


@shared_task(name="apps.notifications.tasks.send_notification_email", bind=True, max_retries=3)
def send_notification_email(self, notification_id):
    notification = Notification.objects.select_related("recipient").filter(pk=notification_id).first()
    if not notification:
        return "Notification no longer exists"
    try:
        send_mail(
            f"EduSphere | {notification.title}",
            f"{notification.message}\n\nOpen EduSphere to view details.",
            settings.DEFAULT_FROM_EMAIL,
            [notification.recipient.email],
            fail_silently=False,
        )
        notification.email_sent = True
        notification.save(update_fields=["email_sent", "updated_at"])
        return "sent"
    except Exception as exc:
        raise self.retry(exc=exc, countdown=60)


@shared_task(name="apps.notifications.tasks.send_assignment_reminders")
def send_assignment_reminders():
    now = timezone.now()
    due_soon = Assignment.objects.filter(
        status="published", due_date__gte=now, due_date__lte=now + timezone.timedelta(hours=24)
    ).select_related("course")
    sent = 0
    for assignment in due_soon:
        recent = Notification.objects.filter(
            title="Assignment reminder",
            message__contains=assignment.title,
            created_at__gte=now - timezone.timedelta(hours=20),
        ).exists()
        if recent:
            continue
        from .services import notify_many

        recipients = assignment.course.enrollments.filter(status="active").values_list("student", flat=True)
        notify_many(
            User.objects.filter(id__in=recipients),
            "Assignment reminder",
            f"'{assignment.title}' is due within 24 hours.",
            "assignment",
            assignment.get_absolute_url(),
        )
        sent += 1
    return f"Queued reminders for {sent} assignments"
