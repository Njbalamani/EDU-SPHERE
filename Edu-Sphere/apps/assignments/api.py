from decimal import Decimal

from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.core.audit import log_action
from apps.core.permissions import has_role
from apps.notifications.services import notify
from .forms import SubmissionForm
from .models import Assignment, Submission


class AssignmentSerializer(serializers.ModelSerializer):
    submission_count = serializers.IntegerField(read_only=True)
    course_title = serializers.CharField(source="course.title", read_only=True)

    class Meta:
        model = Assignment
        fields = (
            "id", "course", "course_title", "module", "lesson", "title", "description", "instructions",
            "due_date", "max_points", "max_file_size_mb", "allowed_extensions", "attachment", "status",
            "submission_count", "created_at",
        )
        read_only_fields = ("id", "created_at")

    def update(self, instance, validated_data):
        validated_data.pop("course", None)
        return super().update(instance, validated_data)


class AssignmentViewSet(viewsets.ModelViewSet):
    serializer_class = AssignmentSerializer

    def get_queryset(self):
        user = self.request.user
        queryset = Assignment.objects.select_related("course")
        if has_role(user, "admin"):
            return queryset
        if has_role(user, "teacher"):
            return queryset.filter(course__instructor=user) | queryset.filter(course__assistant_instructors=user)
        return queryset.filter(
            status="published", course__enrollments__student=user, course__enrollments__status="active"
        ).distinct()

    def perform_create(self, serializer):
        if not has_role(self.request.user, "teacher"):
            raise PermissionDenied("Only teachers can create assignments.")
        assignment = serializer.save(created_by=self.request.user)
        log_action("CREATE", f"API created assignment {assignment.title}", self.request.user, assignment, self.request)

    def perform_update(self, serializer):
        if not serializer.instance.course.can_manage(self.request.user):
            raise PermissionDenied("You do not manage this assignment.")
        serializer.save()


class SubmissionSerializer(serializers.ModelSerializer):
    student_email = serializers.CharField(source="student.email", read_only=True)
    assignment_title = serializers.CharField(source="assignment.title", read_only=True)
    percentage = serializers.FloatField(read_only=True)

    class Meta:
        model = Submission
        fields = (
            "id", "assignment", "assignment_title", "student", "student_email", "file", "text_answer",
            "submitted_at", "status", "grade", "feedback", "graded_at", "graded_by", "percentage",
        )
        read_only_fields = ("id", "student", "submitted_at", "status", "grade", "feedback", "graded_at", "graded_by")

    def validate(self, attrs):
        assignment = attrs.get("assignment") or (self.instance.assignment if self.instance else None)
        if assignment is None:
            raise ValidationError("An assignment is required.")
        if assignment.status != "published":
            raise ValidationError("This assignment is not open for submissions.")
        document = attrs.get("file")
        text_answer = attrs.get("text_answer") or ""
        if document:
            allowed = assignment.allowed_extensions or [".pdf", ".docx", ".zip"]
            extension = "." + document.name.rsplit(".", 1)[-1].lower() if "." in document.name else ""
            if extension not in allowed:
                raise ValidationError(f"Allowed file types: {', '.join(allowed)}")
            limit = assignment.max_file_size_mb * 1024 * 1024
            if document.size > limit:
                raise ValidationError(f"Files must be smaller than {assignment.max_file_size_mb} MB.")
        if not document and not text_answer.strip():
            raise ValidationError("Attach a file or write an answer before submitting.")
        return attrs

    def update(self, instance, validated_data):
        validated_data.pop("assignment", None)
        return super().update(instance, validated_data)


class SubmissionViewSet(viewsets.ModelViewSet):
    serializer_class = SubmissionSerializer

    def get_queryset(self):
        user = self.request.user
        queryset = Submission.objects.select_related("assignment", "student")
        if has_role(user, "admin"):
            return queryset
        if has_role(user, "teacher"):
            return queryset.filter(assignment__course__instructor=user)
        return queryset.filter(student=user)

    def perform_create(self, serializer):
        assignment = serializer.validated_data["assignment"]
        if not assignment.course.enrollments.filter(student=self.request.user, status="active").exists():
            raise PermissionDenied("You are not enrolled in this course.")
        submission = serializer.save(student=self.request.user)
        log_action("SUBMIT", f"API submitted {assignment.title}", self.request.user, submission, self.request)

    def perform_update(self, serializer):
        if serializer.instance.student_id != self.request.user.pk:
            raise PermissionDenied("You cannot edit another learner's submission.")

    @action(detail=True, methods=["post"], permission_classes=[IsAuthenticated])
    def grade(self, request, pk=None):
        submission = self.get_object()
        if not submission.assignment.course.can_manage(request.user):
            raise PermissionDenied("Only the course instructor may grade.")
        try:
            grade = Decimal(str(request.data.get("grade", "")))
        except Exception:
            raise ValidationError({"grade": "A numeric grade is required."})
        if grade < 0 or grade > submission.assignment.max_points:
            raise ValidationError({"grade": "Grade is outside the allowed range."})
        submission.grade = grade
        submission.feedback = request.data.get("feedback", "")
        submission.status = Submission.STATUS_GRADED
        submission.graded_by = request.user
        from django.utils import timezone

        submission.graded_at = timezone.now()
        submission.save()
        log_action("GRADE", f"API graded {submission.assignment.title}", request.user, submission, request)
        notify(
            submission.student,
            "Feedback received",
            f"'{submission.assignment.title}' graded: {grade}/{submission.assignment.max_points}.",
            "feedback",
            submission.assignment.get_absolute_url(),
        )
        return Response(SubmissionSerializer(submission).data)
