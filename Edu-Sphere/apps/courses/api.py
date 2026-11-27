from django.db import transaction
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from apps.core.audit import log_action
from apps.core.permissions import has_role
from apps.notifications.services import notify
from .models import Course, CourseModule, Enrollment, Lesson, LessonProgress


class ModuleSerializer(serializers.ModelSerializer):
    class Meta:
        model = CourseModule
        fields = ("id", "title", "description", "order")


class LessonSerializer(serializers.ModelSerializer):
    module_title = serializers.CharField(source="module.title", read_only=True)
    download_token = serializers.SerializerMethodField()

    class Meta:
        model = Lesson
        fields = (
            "id", "module", "module_title", "title", "slug", "content", "video_url", "duration_minutes",
            "order", "is_preview", "download_token",
        )

    def get_download_token(self, obj):
        request = self.context.get("request")
        if request and request.user.is_authenticated and obj.video_file:
            from .video import issue_media_token

            return issue_media_token(obj.pk, request.user.pk)
        return None


class CourseSerializer(serializers.ModelSerializer):
    lesson_count = serializers.IntegerField(read_only=True)
    enrolled_count = serializers.IntegerField(read_only=True)
    modules = ModuleSerializer(many=True, read_only=True)
    instructor_name = serializers.CharField(source="instructor.full_name", read_only=True, default="")

    class Meta:
        model = Course
        fields = (
            "id", "title", "slug", "description", "instructor", "instructor_name", "category", "level",
            "language", "duration_hours", "thumbnail", "status", "featured", "tags", "lesson_count",
            "enrolled_count", "modules", "created_at",
        )
        read_only_fields = ("id", "slug", "created_at")


class CourseViewSet(viewsets.ModelViewSet):
    queryset = Course.objects.select_related("instructor").prefetch_related("modules")
    serializer_class = CourseSerializer

    def get_permissions(self):
        if self.action in {"list", "retrieve"}:
            return [AllowAny()]
        return [IsAuthenticated()]

    def get_queryset(self):
        user = self.request.user
        if self.action in {"list", "retrieve"}:
            if user.is_authenticated and has_role(user, "admin"):
                return self.queryset
            if user.is_authenticated and has_role(user, "teacher"):
                return self.queryset.filter(status="published") | self.queryset.filter(instructor=user)
            return self.queryset.filter(status="published")
        if user.is_authenticated and has_role(user, "admin"):
            return self.queryset
        if self.action == "lessons" and user.is_authenticated:
            staff_courses = self.queryset.filter(instructor=user) | self.queryset.filter(assistant_instructors=user)
            enrolled_courses = self.queryset.filter(
                status="published", enrollments__student=user, enrollments__status="active"
            )
            return (staff_courses | enrolled_courses).distinct()
        return self.queryset.filter(instructor=user) | self.queryset.filter(assistant_instructors=user)

    def perform_create(self, serializer):
        if not has_role(self.request.user, "teacher"):
            raise PermissionDenied("Only teachers and administrators can create courses.")
        course = serializer.save(instructor=self.request.user)
        log_action("CREATE", f"API created course {course.title}", self.request.user, course, self.request)

    def perform_update(self, serializer):
        if not serializer.instance.can_manage(self.request.user):
            raise PermissionDenied("You do not manage this course.")
        serializer.save()

    @action(detail=True, methods=["get"], permission_classes=[IsAuthenticated])
    def lessons(self, request, pk=None):
        course = self.get_object()
        lessons = Lesson.objects.filter(module__course=course).select_related("module")
        if not (course.can_manage(request.user) or course.enrollments.filter(student=request.user, status="active").exists()):
            lessons = lessons.filter(is_preview=True)
        return Response(LessonSerializer(lessons, many=True, context={"request": request}).data)


class EnrollmentSerializer(serializers.ModelSerializer):
    course_title = serializers.CharField(source="course.title", read_only=True)
    progress_percent = serializers.IntegerField(read_only=True)

    class Meta:
        model = Enrollment
        fields = ("id", "student", "course", "course_title", "status", "progress_percent", "created_at", "completed_at")
        read_only_fields = ("student", "completed_at")


class EnrollmentViewSet(viewsets.ModelViewSet):
    serializer_class = EnrollmentSerializer

    def get_queryset(self):
        user = self.request.user
        if has_role(user, "admin"):
            return Enrollment.objects.select_related("course")
        if has_role(user, "teacher"):
            return Enrollment.objects.filter(course__instructor=user).select_related("course")
        return Enrollment.objects.filter(student=user).select_related("course")

    def perform_create(self, serializer):
        course = serializer.validated_data["course"]
        if not course.is_published:
            raise ValidationError("Course is not published.")
        enrollment = serializer.save(student=self.request.user)
        log_action("ENROLL", f"API enrolled in {course.title}", self.request.user, enrollment, self.request)
        notify(self.request.user, "Enrollment confirmed", f"You joined {course.title}.", "course", course.get_absolute_url())


class LessonProgressSerializer(serializers.ModelSerializer):
    lesson_title = serializers.CharField(source="lesson.title", read_only=True)

    class Meta:
        model = LessonProgress
        fields = ("id", "enrollment", "lesson", "lesson_title", "completed", "watched_seconds", "last_position", "updated_at")


class LessonProgressViewSet(viewsets.ModelViewSet):
    serializer_class = LessonProgressSerializer

    def get_queryset(self):
        user = self.request.user
        if has_role(user, "admin"):
            return LessonProgress.objects.all()
        return LessonProgress.objects.filter(enrollment__student=user)

    def _validate_progress(self, serializer):
        enrollment = serializer.validated_data.get("enrollment") or (
            serializer.instance.enrollment if serializer.instance else None
        )
        lesson = serializer.validated_data.get("lesson") or (serializer.instance.lesson if serializer.instance else None)
        if enrollment.student_id != self.request.user.pk and not has_role(self.request.user, "admin"):
            raise PermissionDenied("You cannot modify another learner's progress.")
        if lesson.module.course_id != enrollment.course_id:
            raise ValidationError({"lesson": "This lesson does not belong to the enrolled course."})
        return enrollment

    def perform_create(self, serializer):
        enrollment = self._validate_progress(serializer)
        progress = serializer.save()
        if progress.completed and enrollment.progress_percent == 100:
            from apps.certificates.services import issue_certificate

            issue_certificate(enrollment, self.request.user)

    def perform_update(self, serializer):
        enrollment = self._validate_progress(serializer)
        progress = serializer.save()
        if progress.completed and enrollment.progress_percent == 100:
            from apps.certificates.services import issue_certificate

            issue_certificate(enrollment, self.request.user)
