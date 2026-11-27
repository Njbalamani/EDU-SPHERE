"""Notification creation helpers with queued email delivery."""

from django.conf import settings

from .models import Notification


def _queue_email(notification):
    if not getattr(settings, "EMAIL_HOST_USER", ""):
        return False
    try:
        from .tasks import send_notification_email

        send_notification_email.delay(notification.pk)
        return True
    except Exception:
        return False


def notify(user, title, message, category="system", link="", send_email=True):
    notification = Notification.objects.create(
        recipient=user, title=title[:200], message=message, category=category, link=link
    )
    if send_email:
        notification.email_sent = _queue_email(notification)
        notification.save(update_fields=["email_sent", "updated_at"])
    return notification


def notify_many(users, title, message, category="system", link="", send_email=True):
    recipients = [user for user in users if user]
    if not recipients:
        return []
    notifications = Notification.objects.bulk_create(
        [
            Notification(recipient=user, title=title[:200], message=message, category=category, link=link)
            for user in recipients
        ]
    )
    if send_email:
        for notification in notifications:
            notification.email_sent = _queue_email(notification)
        Notification.objects.bulk_update(notifications, ["email_sent", "updated_at"])
    return notifications
