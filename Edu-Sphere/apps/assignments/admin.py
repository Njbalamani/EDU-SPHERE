from django.contrib import admin

from .models import Assignment, Submission


@admin.register(Assignment)
class AssignmentAdmin(admin.ModelAdmin):
    list_display = ("title", "course", "due_date", "max_points", "status")
    list_filter = ("status", "course")
    search_fields = ("title", "description")


@admin.register(Submission)
class SubmissionAdmin(admin.ModelAdmin):
    list_display = ("student", "assignment", "status", "grade", "submitted_at")
    list_filter = ("status", "assignment__course")
    search_fields = ("student__email", "assignment__title")
