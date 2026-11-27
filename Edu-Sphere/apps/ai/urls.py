from django.urls import path

from . import views

urlpatterns = [
    path("", views.assistant_page, name="ai-assistant"),
    path("ask/", views.ask, name="ai-ask"),
    path("recommendations/", views.recommendations_page, name="recommendations"),
    path("recommendations/refresh/", views.refresh_recommendations, name="recommendations-refresh"),
    path("recommendations/<int:pk>/update/", views.update_recommendation, name="recommendation-update"),
]
