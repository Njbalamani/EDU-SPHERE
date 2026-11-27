from django.db import connection
from django.http import JsonResponse
from django.shortcuts import render

from apps.courses.models import Course
from apps.users.models import User


def landing(request):
    courses = Course.objects.filter(status="published").select_related("instructor").order_by("-featured", "title")[:6]
    stats = {
        "courses": Course.objects.filter(status="published").count(),
        "learners": User.objects.filter(role="student").count(),
        "mentors": User.objects.filter(role="teacher").count(),
    }
    return render(request, "landing.html", {"courses": courses, "stats": stats})


def health_check(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        return JsonResponse({"status": "ok", "database": "connected"})
    except Exception as exc:
        return JsonResponse({"status": "error", "detail": str(exc)}, status=503)
