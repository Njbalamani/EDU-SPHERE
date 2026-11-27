"""AI assistant pages and recommendation management."""

import json

from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_POST

from apps.core.permissions import role_required
from .models import AIInteraction, LearningRecommendation
from .services import ask_assistant, generate_recommendations


def assistant_page(request):
    history = AIInteraction.objects.filter(user=request.user).order_by("-created_at")[:12] if request.user.is_authenticated else []
    return render(request, "ai/assistant.html", {"history": history})


@require_POST
def ask(request):
    if not request.user.is_authenticated:
        return JsonResponse({"error": "Sign in to use the AI assistant."}, status=401)
    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({"error": "Invalid JSON payload."}, status=400)
    if not isinstance(payload, dict) or not isinstance(payload.get("prompt"), str):
        return JsonResponse({"error": "A text prompt is required."}, status=400)
    prompt = payload["prompt"].strip()
    if not prompt or len(prompt) > 1000:
        return JsonResponse({"error": "Enter a prompt between 1 and 1000 characters."}, status=400)
    response = ask_assistant(request.user, prompt, payload.get("course_id"))
    return JsonResponse(response)


@role_required("student")
def recommendations_page(request):
    recommendations = LearningRecommendation.objects.filter(student=request.user, is_dismissed=False)
    if not recommendations.exists():
        generate_recommendations(request.user)
        recommendations = LearningRecommendation.objects.filter(student=request.user, is_dismissed=False)
    return render(request, "ai/recommendations.html", {"recommendations": recommendations})


@role_required("student")
@require_POST
def refresh_recommendations(request):
    created = generate_recommendations(request.user)
    messages.success(request, f"Refreshed {len(created)} personalised recommendations.")
    return redirect_to_recommendations()


def redirect_to_recommendations():
    from django.shortcuts import redirect

    return redirect("recommendations")


@role_required("student")
@require_POST
def update_recommendation(request, pk):
    recommendation = get_recommendation(request.user, pk)
    action = request.POST.get("action")
    if action == "dismiss":
        recommendation.is_dismissed = True
    elif action == "complete":
        recommendation.is_completed = True
    recommendation.save(update_fields=["is_dismissed", "is_completed", "updated_at"])
    return JsonResponse({"ok": True, "dismissed": recommendation.is_dismissed})


def get_recommendation(user, pk):
    from django.shortcuts import get_object_or_404

    return get_object_or_404(LearningRecommendation, pk=pk, student=user)
