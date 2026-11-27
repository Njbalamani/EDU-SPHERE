from django.contrib import admin

from .models import AIInteraction, LearningRecommendation


@admin.register(LearningRecommendation)
class RecommendationAdmin(admin.ModelAdmin):
    list_display = ("student", "kind", "title", "priority", "score", "is_dismissed")
    list_filter = ("kind", "is_dismissed")
    search_fields = ("title", "topic", "student__email")


@admin.register(AIInteraction)
class InteractionAdmin(admin.ModelAdmin):
    list_display = ("user", "intent", "prompt", "created_at")
    list_filter = ("intent",)
    search_fields = ("prompt", "user__email")
