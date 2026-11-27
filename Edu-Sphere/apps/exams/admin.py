from django.contrib import admin

from .models import ExamAttempt, ExamResult, Question, Quiz


@admin.register(Quiz)
class QuizAdmin(admin.ModelAdmin):
    list_display = ("title", "course", "duration_minutes", "passing_score", "is_published")
    list_filter = ("is_published", "course")
    search_fields = ("title", "description")


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ("text", "quiz", "topic", "difficulty", "points")
    list_filter = ("quiz", "difficulty", "topic")


@admin.register(ExamAttempt)
class AttemptAdmin(admin.ModelAdmin):
    list_display = ("student", "quiz", "started_at", "status", "expires_at")
    list_filter = ("status", "quiz")


@admin.register(ExamResult)
class ResultAdmin(admin.ModelAdmin):
    list_display = ("student", "quiz", "score", "max_score", "percentage", "passed")
    list_filter = ("passed", "quiz")
