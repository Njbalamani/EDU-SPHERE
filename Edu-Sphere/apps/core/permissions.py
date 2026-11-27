"""RBAC helpers for Django views and Django REST Framework."""

from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponseForbidden
from rest_framework.permissions import BasePermission

ROLE_ADMIN = "admin"
ROLE_TEACHER = "teacher"
ROLE_STUDENT = "student"


def has_role(user, *roles):
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser or getattr(user, "role", None) == ROLE_ADMIN:
        return True
    return getattr(user, "role", None) in roles


def role_required(*roles):
    def decorator(view_func):
        @wraps(view_func)
        @login_required
        def wrapped(request, *args, **kwargs):
            if not has_role(request.user, *roles):
                from .models import AuditLog

                messages.error(request, "You do not have permission to access that area.")
                AuditLog.record(
                    "ACCESS_DENIED",
                    f"Denied {request.path} for {request.user}",
                    actor=request.user,
                    request=request,
                )
                return HttpResponseForbidden(render_forbidden(request))
            return view_func(request, *args, **kwargs)

        return wrapped

    return decorator


def render_forbidden(request):
    from django.template.loader import render_to_string

    try:
        return render_to_string("errors/403.html", request=request)
    except Exception:
        return "<h1>403 - Forbidden</h1><p>You do not have permission to view this page.</p>"


def owns_or_staff(user, owner):
    return bool(user and (has_role(user, ROLE_ADMIN) or user.pk == getattr(owner, "pk", None)))


class IsAdmin(BasePermission):
    def has_permission(self, request, view):
        return has_role(request.user, ROLE_ADMIN)


class IsTeacher(BasePermission):
    def has_permission(self, request, view):
        return has_role(request.user, ROLE_TEACHER)


class IsStudent(BasePermission):
    def has_permission(self, request, view):
        return has_role(request.user, ROLE_STUDENT)


class IsTeacherOrAdmin(BasePermission):
    def has_permission(self, request, view):
        return has_role(request.user, ROLE_TEACHER)


class IsSelfOrAdmin(BasePermission):
    def has_object_permission(self, request, view, obj):
        target = obj if getattr(obj, "pk", None) == request.user.pk else getattr(obj, "user", None)
        return owns_or_staff(request.user, target)


class IsEnrolledOrInstructor(BasePermission):
    message = "You must be enrolled in this course or instruct it."

    def has_object_permission(self, request, view, obj):
        from apps.courses.models import Enrollment

        course = obj if hasattr(obj, "instructors") else getattr(obj, "course", None)
        if course is None:
            return False
        if has_role(request.user, ROLE_ADMIN) or course.instructor_id == request.user.pk:
            return True
        if course.assistant_instructors.filter(pk=request.user.pk).exists():
            return True
        return Enrollment.objects.filter(student=request.user, course=course, status="active").exists()


class ReadOnlyForStudents(BasePermission):
    def has_permission(self, request, view):
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return True
        return has_role(request.user, ROLE_TEACHER)
