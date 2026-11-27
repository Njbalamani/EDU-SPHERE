"""Notification inbox and read-state endpoints."""

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from .models import Notification


@login_required
def notification_list(request):
    notifications = Notification.objects.filter(recipient=request.user).select_related("recipient")[:60]
    unread = Notification.objects.filter(recipient=request.user, is_read=False).count()
    return render(request, "notifications/list.html", {"notifications": notifications, "unread": unread})


@login_required
@require_POST
def mark_read(request, pk):
    notification = Notification.objects.filter(pk=pk, recipient=request.user).first()
    if notification:
        notification.mark_read()
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return JsonResponse({"ok": True, "unread": Notification.objects.filter(recipient=request.user, is_read=False).count()})
    return redirect("notification-list")


@login_required
@require_POST
def mark_all_read(request):
    from django.utils import timezone

    Notification.objects.filter(recipient=request.user, is_read=False).update(
        is_read=True, read_at=timezone.now()
    )
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return JsonResponse({"ok": True, "unread": 0})
    return redirect("notification-list")


@login_required
def unread_count(request):
    return JsonResponse({"unread": Notification.objects.filter(recipient=request.user, is_read=False).count()})
