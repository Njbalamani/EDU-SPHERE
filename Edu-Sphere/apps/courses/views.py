"""Course browsing, authoring, video learning and progress tracking."""

import mimetypes

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Prefetch
from django.http import FileResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.core.audit import log_action
from apps.core.permissions import has_role, role_required
from apps.notifications.services import notify
from .forms import AttachmentForm, CourseForm, LessonForm, ModuleFormSet
from .models import Course, Enrollment, Lesson, LessonAttachment, LessonProgress
from .video import issue_attachment_token, issue_media_token, read_attachment_token, read_media_token


def _course_or_404(slug):
    return get_object_or_404(
        Course.objects.select_related("instructor").prefetch_related("assistant_instructors"), slug=slug
    )


def _enrolled(user, course):
    if not user.is_authenticated:
        return None
    return Enrollment.objects.filter(student=user, course=course, status="active").first()


def course_list(request):
    queryset = Course.objects.filter(status=Course.STATUS_PUBLISHED).select_related("instructor")
    query = request.GET.get("q", "").strip()
    category = request.GET.get("category", "").strip()
    level = request.GET.get("level", "").strip()
    if query:
        queryset = queryset.filter(title__icontains=query) | queryset.filter(description__icontains=query)
    if category:
        queryset = queryset.filter(category__icontains=category)
    if level:
        queryset = queryset.filter(level=level)
    categories = Course.objects.filter(status="published").values_list("category", flat=True).distinct()
    return render(
        request,
        "courses/list.html",
        {"courses": queryset.order_by("-featured", "title"), "categories": categories, "query": query},
    )


def course_detail(request, slug):
    course = _course_or_404(slug)
    if not course.is_published and not course.can_manage(request.user) and not has_role(request.user, "admin"):
        raise PermissionDenied("This course is not published.")
    modules = course.modules.prefetch_related(
        Prefetch("lessons", queryset=Lesson.objects.order_by("order", "created_at"))
    )
    enrollment = _enrolled(request.user, course)
    progress = {}
    if enrollment:
        progress = {
            item.lesson_id: item for item in LessonProgress.objects.filter(enrollment=enrollment)
        }
    return render(
        request,
        "courses/detail.html",
        {
            "course": course,
            "modules": modules,
            "enrollment": enrollment,
            "progress": progress,
            "can_manage": course.can_manage(request.user),
        },
    )


@role_required("teacher", "admin")
def course_form(request, slug=None):
    course = _course_or_404(slug) if slug else None
    if course and not course.can_manage(request.user):
        raise PermissionDenied("You cannot edit this course.")
    if request.method == "POST":
        form = CourseForm(request.POST, request.FILES, instance=course)
        formset = ModuleFormSet(request.POST, instance=course) if course else None
        if form.is_valid() and (formset is None or formset.is_valid()):
            saved = form.save(commit=False)
            if not saved.instructor_id:
                saved.instructor = request.user
            saved.save()
            if formset:
                formset.save()
            log_action("CREATE" if not course else "UPDATE", f"Course {saved.title}", request.user, saved, request)
            messages.success(request, "Course saved successfully.")
            return redirect("course-detail", slug=saved.slug)
        messages.error(request, "Please correct the errors below.")
    else:
        form = CourseForm(instance=course)
        formset = ModuleFormSet(instance=course) if course else None
    return render(request, "courses/form.html", {"form": form, "formset": formset, "course": course})


@role_required("teacher", "admin")
@require_POST
def toggle_publish(request, slug):
    course = _course_or_404(slug)
    if not course.can_manage(request.user):
        raise PermissionDenied("You cannot publish this course.")
    course.status = Course.STATUS_DRAFT if course.is_published else Course.STATUS_PUBLISHED
    course.save(update_fields=["status", "updated_at"])
    log_action("UPDATE", f"Course {course.title} -> {course.status}", request.user, course, request)
    messages.success(request, f"Course is now {course.status}.")
    return redirect("course-detail", slug=slug)


@role_required("student")
@require_POST
def enroll(request, slug):
    course = _course_or_404(slug)
    if not course.is_published:
        messages.error(request, "This course is not open for enrollment.")
        return redirect("course-detail", slug=slug)
    enrollment, created = Enrollment.objects.get_or_create(student=request.user, course=course)
    if created:
        log_action("ENROLL", f"Enrolled in {course.title}", request.user, enrollment, request)
        notify(
            request.user,
            "Enrollment confirmed",
            f"You are now enrolled in '{course.title}'. Start learning today!",
            "course",
            course.get_absolute_url(),
        )
        messages.success(request, f"You are enrolled in {course.title}.")
    else:
        messages.info(request, "You are already enrolled in this course.")
    return redirect("course-detail", slug=slug)


def lesson_view(request, slug, lesson_slug, lesson_id):
    course = _course_or_404(slug)
    lesson = get_object_or_404(Lesson.objects.select_related("module"), pk=lesson_id, slug=lesson_slug, module__course=course)
    enrollment = _enrolled(request.user, course)
    can_manage = course.can_manage(request.user)
    if not lesson.is_preview and not enrollment and not can_manage:
        messages.warning(request, "Enroll in this course to watch this lesson.")
        return redirect("course-detail", slug=slug)
    progress = None
    if enrollment:
        progress = LessonProgress.objects.filter(enrollment=enrollment, lesson=lesson).first()
    attachments = []
    for attachment in lesson.attachments.all():
        attachments.append(
            {
                "title": attachment.title,
                "token": issue_attachment_token(attachment.pk, request.user.pk if request.user.is_authenticated else 0),
            }
        )
    token = None
    if lesson.video_file and (enrollment or lesson.is_preview or can_manage):
        token = issue_media_token(lesson.pk, request.user.pk if request.user.is_authenticated else 0)
    return render(
        request,
        "courses/lesson.html",
        {
            "course": course,
            "lesson": lesson,
            "enrollment": enrollment,
            "progress": progress,
            "attachments": attachments,
            "video_token": token,
            "can_manage": can_manage,
        },
    )


@role_required("student")
@require_POST
def update_progress(request, lesson_id):
    lesson = get_object_or_404(Lesson, pk=lesson_id)
    enrollment = get_object_or_404(Enrollment, student=request.user, course=lesson.module.course, status="active")
    record, _ = LessonProgress.objects.get_or_create(enrollment=enrollment, lesson=lesson)
    try:
        watched = max(0, min(int(request.POST.get("watched_seconds", record.watched_seconds)), 86400))
        position = max(0, min(int(request.POST.get("position", record.last_position)), 86400))
    except (TypeError, ValueError):
        return JsonResponse({"error": "Invalid progress payload."}, status=400)
    complete_flag = str(request.POST.get("completed", "")).lower() in {"1", "true", "yes"}
    duration_seconds = lesson.duration_minutes * 60
    if complete_flag or (duration_seconds and position >= duration_seconds * 0.9):
        record.mark_complete(position)
        log_action("UPDATE", f"Completed lesson {lesson.title}", request.user, record, request)
    else:
        record.watched_seconds = max(record.watched_seconds, watched)
        record.last_position = position
        record.save(update_fields=["watched_seconds", "last_position", "updated_at"])
    if enrollment.progress_percent == 100:
        from apps.certificates.services import issue_certificate

        issue_certificate(enrollment, request.user)
    return JsonResponse(
        {
            "completed": record.completed,
            "watched_seconds": record.watched_seconds,
            "last_position": record.last_position,
            "course_progress": enrollment.progress_percent,
        }
    )


@role_required("teacher", "admin")
def lesson_form(request, slug, lesson_id=None):
    course = _course_or_404(slug)
    if not course.can_manage(request.user):
        raise PermissionDenied("You cannot edit this course.")
    lesson = get_object_or_404(Lesson, pk=lesson_id, module__course=course) if lesson_id else None
    if request.method == "POST":
        form = LessonForm(request.POST, request.FILES, instance=lesson, course=course)
        if form.is_valid():
            saved = form.save()
            log_action("CREATE" if not lesson else "UPDATE", f"Lesson {saved.title}", request.user, saved, request)
            messages.success(request, "Lesson saved.")
            return redirect("lesson-view", slug=slug, lesson_slug=saved.slug, lesson_id=saved.pk)
        messages.error(request, "Please correct the errors below.")
    else:
        form = LessonForm(instance=lesson, course=course)
    return render(request, "courses/lesson_form.html", {"form": form, "course": course, "lesson": lesson})


@role_required("teacher", "admin")
@require_POST
def attachment_upload(request, lesson_id):
    lesson = get_object_or_404(Lesson, pk=lesson_id)
    if not lesson.course.can_manage(request.user):
        raise PermissionDenied("You cannot modify this lesson.")
    form = AttachmentForm(request.POST, request.FILES)
    if form.is_valid():
        attachment = form.save(commit=False)
        attachment.lesson = lesson
        attachment.save()
        messages.success(request, "Attachment added.")
    else:
        messages.error(request, "Invalid attachment: " + " ".join(form.errors.as_text().split("\n")))
    return redirect("lesson-view", slug=lesson.course.slug, lesson_slug=lesson.slug, lesson_id=lesson.pk)


def protected_video(request, token):
    payload = read_media_token(token)
    if not payload:
        return JsonResponse({"error": "This media link has expired."}, status=403)
    lesson = get_object_or_404(Lesson, pk=payload.get("lesson"))
    expected_user = payload.get("user")
    if expected_user == 0:
        if not lesson.is_preview:
            return JsonResponse({"error": "Authentication required for this resource."}, status=403)
    elif not request.user.is_authenticated or request.user.pk != expected_user:
        return JsonResponse({"error": "Authentication required for this resource."}, status=403)
    enrollment = _enrolled(request.user, lesson.course)
    if not lesson.is_preview and not enrollment and not lesson.course.can_manage(request.user):
        return JsonResponse({"error": "Enrollment required."}, status=403)
    if lesson.video_file:
        content_type = mimetypes.guess_type(lesson.video_file.name)[0] or "application/octet-stream"
        response = FileResponse(lesson.video_file.open("rb"), content_type=content_type)
        response["Content-Disposition"] = 'inline; filename="lesson-video"'
        response["Cache-Control"] = "private, max-age=3600"
        response["X-Content-Type-Options"] = "nosniff"
        return response
    if lesson.video_url:
        return redirect(lesson.video_url)
    return JsonResponse({"error": "No video is attached to this lesson."}, status=404)


def protected_attachment(request, token):
    payload = read_attachment_token(token)
    if not payload:
        return JsonResponse({"error": "Invalid or expired document link."}, status=403)
    attachment = get_object_or_404(LessonAttachment, pk=payload.get("attachment"))
    lesson = attachment.lesson
    expected_user = payload.get("user")
    if expected_user == 0:
        if not lesson.is_preview:
            return JsonResponse({"error": "Authentication required for this resource."}, status=403)
    elif not request.user.is_authenticated or request.user.pk != expected_user:
        return JsonResponse({"error": "Invalid or expired document link."}, status=403)
    if (
        not lesson.is_preview
        and not _enrolled(request.user, lesson.course)
        and not lesson.course.can_manage(request.user)
    ):
        return JsonResponse({"error": "Enrollment required."}, status=403)
    content_type = mimetypes.guess_type(attachment.file.name)[0] or "application/octet-stream"
    response = FileResponse(attachment.file.open("rb"), content_type=content_type)
    filename = attachment.file.name.rsplit("/", 1)[-1]
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response["X-Content-Type-Options"] = "nosniff"
    return response
