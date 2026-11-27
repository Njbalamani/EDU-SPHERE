from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import has_role
from .models import AIInteraction, LearningRecommendation
from .services import ask_assistant, generate_recommendations


class RecommendationSerializer(serializers.ModelSerializer):
    class Meta:
        model = LearningRecommendation
        fields = (
            "id", "kind", "topic", "title", "description", "reason", "score", "priority",
            "resource_url", "course", "is_dismissed", "is_completed", "created_at",
        )
        read_only_fields = ("id", "student", "created_at")


class RecommendationViewSet(viewsets.ModelViewSet):
    serializer_class = RecommendationSerializer

    def get_queryset(self):
        user = self.request.user
        if has_role(user, "admin"):
            return LearningRecommendation.objects.all()
        return LearningRecommendation.objects.filter(student=user)

    def perform_create(self, serializer):
        if not has_role(self.request.user, "student"):
            raise PermissionDenied("Recommendations belong to learners.")
        serializer.save(student=self.request.user)

    @action(detail=False, methods=["post"])
    def refresh(self, request):
        if not has_role(request.user, "student"):
            raise PermissionDenied("Only learners have recommendations.")
        created = generate_recommendations(request.user)
        return Response({"created": len(created)})


class AIAskView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if not isinstance(request.data, dict) or not isinstance(request.data.get("prompt"), str):
            return Response({"error": "A text prompt is required."}, status=400)
        prompt = request.data["prompt"].strip()
        if not prompt or len(prompt) > 1000:
            return Response({"error": "A prompt of 1-1000 characters is required."}, status=400)
        return Response(ask_assistant(request.user, prompt, request.data.get("course_id")))


class AIHistoryView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        interactions = AIInteraction.objects.filter(user=request.user).order_by("-created_at")[:50]
        return Response(
            [
                {
                    "id": item.pk,
                    "prompt": item.prompt,
                    "response": item.response,
                    "intent": item.intent,
                    "created_at": item.created_at,
                }
                for item in interactions
            ]
        )
