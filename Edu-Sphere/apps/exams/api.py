from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from apps.core.permissions import has_role
from .models import ExamAttempt, ExamResult, Question, Quiz
from .services import build_attempt, evaluate_attempt, ordered_questions, parse_questions, replace_questions


class QuestionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Question
        fields = ("id", "text", "options", "correct_index", "explanation", "topic", "difficulty", "points", "order")
        extra_kwargs = {"correct_index": {"write_only": True}}


class QuizSerializer(serializers.ModelSerializer):
    question_count = serializers.IntegerField(read_only=True)
    questions_text = serializers.CharField(write_only=True, required=False)

    class Meta:
        model = Quiz
        fields = (
            "id", "course", "title", "slug", "description", "duration_minutes", "passing_score", "max_attempts",
            "randomize_questions", "show_answers", "is_published", "question_count", "questions_text", "created_at",
        )
        read_only_fields = ("id", "slug", "created_at")

    def create(self, validated_data):
        text = validated_data.pop("questions_text", None)
        if text:
            try:
                parse_questions(text)
            except ValueError as exc:
                raise ValidationError({"questions_text": str(exc)})
        quiz = super().create(validated_data)
        if text:
            replace_questions(quiz, text)
        return quiz

    def update(self, instance, validated_data):
        validated_data.pop("course", None)
        return super().update(instance, validated_data)


class QuizViewSet(viewsets.ModelViewSet):
    serializer_class = QuizSerializer

    def get_queryset(self):
        user = self.request.user
        queryset = Quiz.objects.select_related("course")
        if has_role(user, "admin"):
            return queryset
        if has_role(user, "teacher"):
            return queryset.filter(course__instructor=user) | queryset.filter(course__assistant_instructors=user)
        if user.is_authenticated:
            return queryset.filter(
                is_published=True, course__enrollments__student=user, course__enrollments__status="active"
            ).distinct()
        return queryset.none()

    def perform_create(self, serializer):
        if not has_role(self.request.user, "teacher"):
            raise PermissionDenied("Only teachers can create examinations.")
        serializer.save(created_by=self.request.user)

    def perform_update(self, serializer):
        if not serializer.instance.course.can_manage(self.request.user):
            raise PermissionDenied("You do not manage this examination.")
        text = serializer.validated_data.get("questions_text")
        if text:
            try:
                parse_questions(text)
            except ValueError as exc:
                raise ValidationError({"questions_text": str(exc)})
        quiz = serializer.save()
        if text:
            replace_questions(quiz, text)

    @action(detail=True, methods=["get"], url_path="questions")
    def questions(self, request, pk=None):
        quiz = self.get_object()
        enrolled = quiz.course.enrollments.filter(student=request.user, status="active").exists()
        if not (quiz.course.can_manage(request.user) or enrolled):
            raise PermissionDenied("Enrollment required.")
        return Response(QuestionSerializer(quiz.questions.all(), many=True).data)

    @action(detail=True, methods=["post"])
    def start(self, request, pk=None):
        quiz = self.get_object()
        try:
            attempt = build_attempt(quiz, request.user, request)
        except (PermissionError, ValueError) as exc:
            raise ValidationError(str(exc))
        return Response(ExamAttemptSerializer(attempt).data)


class ExamAttemptSerializer(serializers.ModelSerializer):
    quiz_title = serializers.CharField(source="quiz.title", read_only=True)
    time_remaining_seconds = serializers.IntegerField(read_only=True)

    class Meta:
        model = ExamAttempt
        fields = (
            "id", "quiz", "quiz_title", "student", "started_at", "expires_at", "submitted_at", "status",
            "answers", "question_order", "time_remaining_seconds",
        )
        read_only_fields = ("id", "student", "started_at", "expires_at", "submitted_at", "status", "question_order")


class ExamAttemptViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ExamAttemptSerializer

    def get_queryset(self):
        user = self.request.user
        if has_role(user, "admin"):
            return ExamAttempt.objects.all()
        return ExamAttempt.objects.filter(student=user)

    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        attempt = self.get_object()
        try:
            result = evaluate_attempt(attempt, request.data.get("answers", {}), request)
        except (ValueError, TimeoutError) as exc:
            raise ValidationError(str(exc))
        return Response(ExamResultSerializer(result).data)


class ExamResultSerializer(serializers.ModelSerializer):
    quiz_title = serializers.CharField(source="quiz.title", read_only=True)
    student_email = serializers.CharField(source="student.email", read_only=True)

    class Meta:
        model = ExamResult
        fields = (
            "id", "attempt", "quiz", "quiz_title", "student", "student_email", "score", "max_score",
            "percentage", "passed", "correct_count", "wrong_count", "unanswered_count", "details", "evaluated_at",
        )
        read_only_fields = fields


class ExamResultViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ExamResultSerializer

    def get_queryset(self):
        user = self.request.user
        queryset = ExamResult.objects.select_related("quiz", "student")
        if has_role(user, "admin"):
            return queryset
        if has_role(user, "teacher"):
            return queryset.filter(quiz__course__instructor=user)
        return queryset.filter(student=user)
