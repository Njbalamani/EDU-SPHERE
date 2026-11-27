"""Examination delivery, submission and result history views."""

from django.contrib import messages
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.core.audit import log_action
from apps.core.permissions import has_role, role_required
from apps.notifications.services import notify_many
from apps.users.models import User
from .forms import QuizForm
from .models import ExamAttempt, ExamResult, Quiz
from .services import build_attempt, evaluate_attempt, ordered_questions, parse_questions, replace_questions


def _manageable_quizzes(user):
    return Quiz.objects.filter(
        Q(course__instructor=user) | Q(course__assistant_instructors=user)
    ).select_related("course")


def quiz_list(request):
    if has_role(request.user, "teacher") and not has_role(request.user, "student"):
        quizzes = _manageable_quizzes(request.user)
    elif has_role(request.user, "admin"):
        quizzes = Quiz.objects.select_related("course").all()
    elif request.user.is_authenticated:
        quizzes = Quiz.objects.filter(
            is_published=True,
            course__enrollments__student=request.user,
            course__enrollments__status="active",
        ).select_related("course").distinct()
    else:
        quizzes = Quiz.objects.none()
    return render(request, "exams/list.html", {"quizzes": quizzes})


def quiz_detail(request, pk):
    quiz = get_object_or_404(Quiz.objects.select_related("course"), pk=pk)
    manageable = quiz.course.can_manage(request.user)
    if not quiz.is_published and not manageable:
        messages.error(request, "This examination is not available.")
        return redirect("quiz-list")
    attempts = ExamAttempt.objects.filter(quiz=quiz, student=request.user).order_by("-started_at") if request.user.is_authenticated else []
    results = ExamResult.objects.filter(quiz=quiz, student=request.user).order_by("-evaluated_at") if request.user.is_authenticated else []
    attempts_used = attempts.count()
    return render(
        request,
        "exams/detail.html",
        {
            "quiz": quiz,
            "attempts": attempts,
            "results": results,
            "attempts_used": attempts_used,
            "attempts_left": max(0, quiz.max_attempts - attempts_used),
            "manageable": manageable,
        },
    )


@role_required("teacher", "admin")
def quiz_form(request, pk=None):
    quiz = get_object_or_404(Quiz, pk=pk) if pk else None
    if quiz and not quiz.course.can_manage(request.user):
        messages.error(request, "You cannot edit this examination.")
        return redirect("quiz-list")
    if request.method == "POST":
        form = QuizForm(request.POST, instance=quiz, user=request.user)
        if form.is_valid():
            saved = form.save(commit=False)
            if not saved.created_by_id:
                saved.created_by = request.user
            try:
                parse_questions(form.cleaned_data["questions_text"])
            except ValueError as exc:
                form.add_error("questions_text", str(exc))
                return render(request, "exams/form.html", {"form": form, "quiz": quiz})
            saved.save()
            replace_questions(saved, form.cleaned_data["questions_text"])
            log_action("CREATE" if not quiz else "UPDATE", f"Exam {saved.title}", request.user, saved, request)
            if saved.is_published and not quiz:
                notify_many(
                    User.objects.filter(enrollments__course=saved.course, enrollments__status="active", role="student"),
                    "New examination",
                    f"'{saved.title}' is now available. Duration: {saved.duration_minutes} minutes.",
                    "exam",
                    saved.get_absolute_url(),
                )
            messages.success(request, "Examination saved.")
            return redirect("quiz-detail", pk=saved.pk)
        messages.error(request, "Please correct the errors below.")
    else:
        form = QuizForm(instance=quiz, user=request.user)
    return render(request, "exams/form.html", {"form": form, "quiz": quiz})


@role_required("student")
@require_POST
def quiz_start(request, pk):
    quiz = get_object_or_404(Quiz, pk=pk)
    try:
        attempt = build_attempt(quiz, request.user, request)
    except PermissionError as exc:
        messages.error(request, str(exc))
        return redirect("quiz-detail", pk=pk)
    except ValueError as exc:
        messages.error(request, str(exc))
        return redirect("quiz-detail", pk=pk)
    return redirect("quiz-take", attempt_id=attempt.pk)


@role_required("student")
def quiz_take(request, attempt_id):
    attempt = get_object_or_404(
        ExamAttempt.objects.select_related("quiz", "quiz__course"), pk=attempt_id, student=request.user
    )
    if attempt.status != ExamAttempt.STATUS_IN_PROGRESS:
        result = getattr(attempt, "result", None)
        if result is None:
            messages.error(request, "This attempt has no result. Please start a new examination.")
            return redirect("quiz-detail", pk=attempt.quiz_id)
        return redirect("exam-result", result_id=result.pk)
    if timezone_expired(attempt):
        attempt.status = ExamAttempt.STATUS_EXPIRED
        attempt.save(update_fields=["status", "updated_at"])
        messages.error(request, "The examination time expired.")
        return redirect("quiz-detail", pk=attempt.quiz_id)
    questions = ordered_questions(attempt)
    if request.method == "POST":
        answers = {
            key.replace("answer_", ""): value
            for key, value in request.POST.items()
            if key.startswith("answer_")
        }
        try:
            result = evaluate_attempt(attempt, answers, request)
        except (ValueError, TimeoutError) as exc:
            messages.error(request, str(exc))
            return redirect("quiz-detail", pk=attempt.quiz_id)
        return redirect("exam-result", result_id=result.pk)
    return render(
        request,
        "exams/take.html",
        {
            "attempt": attempt,
            "quiz": attempt.quiz,
            "questions": questions,
            "seconds_remaining": attempt.time_remaining_seconds,
        },
    )


def timezone_expired(attempt):
    from django.utils import timezone

    return timezone.now() > attempt.expires_at


def exam_result(request, result_id):
    result = get_object_or_404(
        ExamResult.objects.select_related("quiz", "quiz__course", "student"), pk=result_id
    )
    if result.student_id != request.user.pk and not result.quiz.course.can_manage(request.user):
        messages.error(request, "You cannot view another learner's result.")
        return redirect("quiz-list")
    return render(request, "exams/result.html", {"result": result, "details": result.details})


def exam_history(request):
    if request.user.is_authenticated:
        results = ExamResult.objects.filter(student=request.user).select_related("quiz", "quiz__course")
    else:
        results = ExamResult.objects.none()
    return render(request, "exams/history.html", {"results": results})
