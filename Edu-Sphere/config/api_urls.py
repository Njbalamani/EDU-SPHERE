"""Versioned REST API routes for EduSphere."""

from django.urls import include, path
from rest_framework import routers
from rest_framework.authtoken.models import Token
from rest_framework.authtoken.serializers import AuthTokenSerializer
from rest_framework.authtoken.views import ObtainAuthToken
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.permissions import AllowAny, IsAuthenticated

from apps.ai.api import AIAskView, AIHistoryView, RecommendationViewSet
from apps.analytics.api import analytics_view
from apps.assignments.api import AssignmentViewSet, SubmissionViewSet
from apps.certificates.api import CertificateViewSet
from apps.courses.api import CourseViewSet, EnrollmentViewSet, LessonProgressViewSet
from apps.exams.api import ExamAttemptViewSet, ExamResultViewSet, QuizViewSet
from apps.notifications.api import NotificationViewSet
from apps.users.api import UserViewSet


class EduSphereTokenView(ObtainAuthToken):
    def post(self, request, *args, **kwargs):
        serializer = self.serializer_class(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        token, _ = Token.objects.get_or_create(user=user)
        return Response(
            {
                "token": token.key,
                "email": user.email,
                "role": user.role,
                "full_name": user.full_name,
            }
        )


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        Token.objects.filter(user=request.user).delete()
        return Response({"logged_out": True})


class PublicAPIRootView(routers.APIRootView):
    permission_classes = [AllowAny]


class PublicRouter(routers.DefaultRouter):
    APIRootView = PublicAPIRootView


router = PublicRouter()
router.register("users", UserViewSet, basename="api-user")
router.register("courses", CourseViewSet, basename="api-course")
router.register("enrollments", EnrollmentViewSet, basename="api-enrollment")
router.register("progress", LessonProgressViewSet, basename="api-progress")
router.register("assignments", AssignmentViewSet, basename="api-assignment")
router.register("submissions", SubmissionViewSet, basename="api-submission")
router.register("quizzes", QuizViewSet, basename="api-quiz")
router.register("attempts", ExamAttemptViewSet, basename="api-attempt")
router.register("results", ExamResultViewSet, basename="api-result")
router.register("certificates", CertificateViewSet, basename="api-certificate")
router.register("notifications", NotificationViewSet, basename="api-notification")
router.register("recommendations", RecommendationViewSet, basename="api-recommendation")

urlpatterns = [
    path("auth/token/", EduSphereTokenView.as_view(), name="api-token"),
    path("auth/logout/", LogoutView.as_view(), name="api-logout"),
    path("ai/ask/", AIAskView.as_view(), name="api-ai-ask"),
    path("ai/history/", AIHistoryView.as_view(), name="api-ai-history"),
    path("analytics/", analytics_view, name="api-analytics"),
    path("", include(router.urls)),
]
