from django.http import JsonResponse
from django.shortcuts import render

from apps.assignments.models import Assignment, Submission
from apps.courses.models import Course
from apps.core.permissions import role_required
from apps.exams.models import ExamAttempt, Quiz
from apps.notifications.models import Notification
from .services import compute_admin_analytics, compute_student_analytics, compute_teacher_analytics


@role_required("student")
def student_dashboard(request):
    analytics = compute_student_analytics(request.user)
    upcoming = Assignment.objects.filter(
        course__enrollments__student=request.user,
        course__enrollments__status="active",
        status="published",
    ).exclude(submissions__student=request.user).order_by("due_date")[:5]
    quizzes = Quiz.objects.filter(
        is_published=True, course__enrollments__student=request.user, course__enrollments__status="active"
    ).distinct()[:5]
    recommendations = request.user.recommendations.filter(is_dismissed=False, is_completed=False)[:4]
    notifications = Notification.objects.filter(recipient=request.user, is_read=False)[:5]
    return render(
        request,
        "dashboards/student.html",
        {
            "analytics": analytics,
            "upcoming": upcoming,
            "quizzes": quizzes,
            "recommendations": recommendations,
            "notifications": notifications,
        },
    )


@role_required("teacher")
def teacher_dashboard(request):
    analytics = compute_teacher_analytics(request.user)
    courses = Course.objects.filter(instructor=request.user) | Course.objects.filter(assistant_instructors=request.user)
    quizzes = Quiz.objects.filter(course__in=courses.distinct())[:6]
    return render(request, "dashboards/teacher.html", {"analytics": analytics, "quizzes": quizzes})


@role_required("admin")
def admin_dashboard(request):
    analytics = compute_admin_analytics()
    return render(request, "dashboards/admin.html", {"analytics": analytics})


def student_analytics_json(request):
    if not request.user.is_authenticated or request.user.role != "student":
        return JsonResponse({"error": "Student access required."}, status=403)
    return JsonResponse(compute_student_analytics(request.user), safe=True, json_dumps_params={"default": str})
