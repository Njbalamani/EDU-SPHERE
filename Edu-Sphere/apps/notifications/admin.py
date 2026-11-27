from django.contrib import admin

from .models import Notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("title", "recipient", "category", "is_read", "email_sent", "created_at")
    list_filter = ("category", "is_read", "email_sent")
    search_fields = ("title", "recipient__email")
