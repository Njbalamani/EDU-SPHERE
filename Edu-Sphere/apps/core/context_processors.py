from django.conf import settings


def site_settings(request):
    return {
        "platform_name": "EduSphere",
        "platform_tagline": "Learn beyond limits.",
        "external_ai_enabled": getattr(settings, "ENABLE_EXTERNAL_AI", False),
    }
