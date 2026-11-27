from django.contrib import messages
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.shortcuts import redirect, render
from django.http import HttpResponseForbidden
from django.utils.http import url_has_allowed_host_and_scheme

from apps.core.models import AuditLog
from apps.core.permissions import has_role, role_required
from .forms import LoginForm, RegistrationForm, StudentProfileForm, TeacherProfileForm, UserUpdateForm
from .models import User


def register(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    if request.method == "POST":
        form = RegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            AuditLog.record("CREATE", f"New {user.role} registered: {user.email}", actor=user, request=request)
            messages.success(request, "Welcome to EduSphere! Your account is ready.")
            login(request, user)
            return redirect("dashboard")
        messages.error(request, "Please correct the highlighted fields.")
    else:
        form = RegistrationForm()
    return render(request, "auth/register.html", {"form": form})


def login_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    if request.method == "POST":
        form = LoginForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            AuditLog.record("LOGIN", f"Signed in as {user.role}", actor=user, request=request)
            messages.success(request, f"Welcome back, {user.first_name or user.email}.")
            next_url = request.GET.get("next") or "dashboard"
            if not url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
                next_url = "dashboard"
            return redirect(next_url)
        messages.error(request, "Invalid email or password.")
    else:
        form = LoginForm()
    return render(request, "auth/login.html", {"form": form})


@login_required
def logout_view(request):
    AuditLog.record("LOGOUT", "Signed out", actor=request.user, request=request)
    logout(request)
    messages.info(request, "You have been signed out.")
    return redirect("landing")


@login_required
def dashboard_redirect(request):
    if has_role(request.user, "admin"):
        return redirect("admin-dashboard")
    if has_role(request.user, "teacher"):
        return redirect("teacher-dashboard")
    return redirect("student-dashboard")


@login_required
def profile_view(request):
    user = request.user
    profile = None
    profile_form = None
    if user.role == User.ROLE_STUDENT and hasattr(user, "student_profile"):
        profile = user.student_profile
        form_class = StudentProfileForm
    elif hasattr(user, "teacher_profile"):
        profile = user.teacher_profile
        form_class = TeacherProfileForm
    if request.method == "POST":
        user_form = UserUpdateForm(request.POST, request.FILES, instance=user)
        profile_form = form_class(request.POST, instance=profile) if profile else None
        password_form = PasswordChangeForm(user, request.POST)
        if "change_password" in request.POST:
            if password_form.is_valid():
                password_form.save()
                update_session_auth_hash(request, password_form.user)
                messages.success(request, "Password updated.")
                return redirect("profile")
        elif user_form.is_valid() and (profile_form is None or profile_form.is_valid()):
            user_form.save()
            if profile_form:
                profile_form.save()
            messages.success(request, "Profile updated.")
            return redirect("profile")
    else:
        user_form = UserUpdateForm(instance=user)
        profile_form = form_class(instance=profile) if profile else None
        password_form = PasswordChangeForm(user)
    return render(
        request,
        "auth/profile.html",
        {"user_form": user_form, "profile_form": profile_form, "password_form": password_form},
    )


@role_required("admin")
def user_management(request):
    users = User.objects.all().order_by("role", "email")
    if request.method == "POST":
        target = User.objects.filter(pk=request.POST.get("user_id")).first()
        new_role = request.POST.get("role")
        if target and new_role in dict(User.ROLE_CHOICES):
            target.role = new_role
            target.is_staff = new_role in {User.ROLE_ADMIN, User.ROLE_TEACHER}
            target.is_superuser = new_role == User.ROLE_ADMIN
            target.save(update_fields=["role", "is_staff", "is_superuser"])
            AuditLog.record("UPDATE", f"Role changed to {new_role} for {target.email}", actor=request.user, target=target, request=request)
            messages.success(request, f"Role updated for {target.email}.")
            return redirect("user-management")
    return render(request, "auth/user_management.html", {"users": users})
