from django.contrib import admin

from .models import Course, CourseModule, Enrollment, Lesson, LessonAttachment, LessonProgress


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ("title", "instructor", "category", "status", "featured", "created_at")
    list_filter = ("status", "level", "category")
    search_fields = ("title", "description")
    prepopulated_fields = {"slug": ("title",)}


@admin.register(CourseModule)
class ModuleAdmin(admin.ModelAdmin):
    list_display = ("title", "course", "order")
    list_filter = ("course",)


@admin.register(Lesson)
class LessonAdmin(admin.ModelAdmin):
    list_display = ("title", "module", "order", "duration_minutes", "is_preview")
    list_filter = ("module__course",)


@admin.register(Enrollment)
class EnrollmentAdmin(admin.ModelAdmin):
    list_display = ("student", "course", "status", "created_at")
    list_filter = ("status", "course")


@admin.register(LessonProgress)
class ProgressAdmin(admin.ModelAdmin):
    list_display = ("enrollment", "lesson", "completed", "watched_seconds")


admin.site.register(LessonAttachment)
