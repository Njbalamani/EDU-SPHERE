"""Root URL configuration for EduSphere."""

from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path

from apps.courses.views import protected_attachment, protected_video
from apps.core.views import health_check, landing

urlpatterns = [
    path("", landing, name="landing"),
    path("health/", health_check, name="health-check"),
    path("admin/", admin.site.urls),
    path("accounts/", include("apps.users.urls")),
    path("courses/", include("apps.courses.urls")),
    path("assignments/", include("apps.assignments.urls")),
    path("exams/", include("apps.exams.urls")),
    path("ai/", include("apps.ai.urls")),
    path("analytics/", include("apps.analytics.urls")),
    path("certificates/", include("apps.certificates.urls")),
    path("notifications/", include("apps.notifications.urls")),
    path("api/", include("config.api_urls")),
    path("protected-video/<str:token>/", protected_video, name="protected-video"),
    path("protected-file/<str:token>/", protected_attachment, name="protected-attachment"),
]

if settings.DEBUG:
    from django.views.static import serve

    urlpatterns += [
        re_path(r"^media/(?P<path>(?!protected/).*)$", serve, {"document_root": settings.MEDIA_ROOT}),
    ]
