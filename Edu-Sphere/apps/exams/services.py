"""Exam authoring helpers and deterministic objective-answer evaluation."""

import random
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from apps.core.audit import log_action
from apps.notifications.services import notify
from .models import ExamAttempt, ExamResult, Question, Quiz

SEPARATORS = {"|", "§"}


def parse_questions(text):
    """Parse teacher-friendly question lines into validated question dictionaries.

    Format: ``Question text | A) Option | B) Option | C) Option | D) Option | ANSWER: B | TOPIC: Algebra``
    Optional keys: POINTS, DIFFICULTY, EXPLANATION.
    """
    questions = []
    for line_number, raw_line in enumerate((text or "").splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [part.strip() for part in line.replace("§", "|").split("|") if part.strip()]
        if len(parts) < 3:
            raise ValueError(f"Line {line_number}: expected a question, options and an ANSWER field.")
        prompt = parts[0]
        options = []
        answer_label = None
        meta = {}
        for part in parts[1:]:
            upper = part.upper()
            if upper.startswith("ANSWER"):
                answer_label = part.split(":", 1)[-1].strip().upper() if ":" in part else ""
            elif upper.startswith(("TOPIC:", "POINTS:", "DIFFICULTY:", "EXPLANATION:")):
                key, value = part.split(":", 1)
                meta[key.strip().lower()] = value.strip()
            else:
                options.append(part)
        if answer_label is None:
            raise ValueError(f"Line {line_number}: missing ANSWER field.")
        labels = Question.LABELS[: len(options)]
        label_map = {label.upper(): index for index, label in enumerate(labels)}
        answer_label = answer_label.lstrip("()").strip()
        if answer_label not in label_map:
            raise ValueError(f"Line {line_number}: ANSWER must be one of {', '.join(labels)}.")
        try:
            points = max(1, int(meta.get("points", 1)))
        except ValueError:
            points = 1
        difficulty = meta.get("difficulty", "medium").lower()
        if difficulty not in dict(Question.DIFFICULTY_CHOICES):
            difficulty = "medium"
        questions.append(
            {
                "text": prompt,
                "options": options,
                "correct_index": label_map[answer_label],
                "explanation": meta.get("explanation", ""),
                "topic": meta.get("topic", "General"),
                "difficulty": difficulty,
                "points": points,
                "order": line_number,
            }
        )
    if not questions:
        raise ValueError("At least one question is required.")
    return questions


def questions_to_text(quiz):
    lines = []
    for question in quiz.questions.all():
        options = " | ".join(
            f"{Question.LABELS[index]}) {option}" for index, option in enumerate(question.options)
        )
        lines.append(
            f"{question.text} | {options} | ANSWER: {Question.LABELS[question.correct_index]} "
            f"| TOPIC: {question.topic} | POINTS: {question.points} | DIFFICULTY: {question.difficulty} "
            f"| EXPLANATION: {question.explanation}"
        )
    return "\n".join(lines)


@transaction.atomic
def replace_questions(quiz, text):
    parsed = parse_questions(text)
    quiz.questions.all().delete()
    return Question.objects.bulk_create([Question(quiz=quiz, **item) for item in parsed])


@transaction.atomic
def build_attempt(quiz, student, request=None):
    """Create a fresh timed attempt after enforcing enrollment and attempt limits."""
    if not quiz.is_published:
        raise PermissionError("This examination is not published.")
    if not quiz.course.enrollments.filter(student=student, status="active").exists():
        raise PermissionError("Enroll in the course before taking this examination.")
    active = ExamAttempt.objects.filter(quiz=quiz, student=student, status=ExamAttempt.STATUS_IN_PROGRESS).first()
    if active and active.expires_at > timezone.now():
        return active
    attempts = ExamAttempt.objects.filter(quiz=quiz, student=student).count()
    if attempts >= quiz.max_attempts:
        raise PermissionError(f"Maximum attempts ({quiz.max_attempts}) reached for this examination.")
    question_ids = list(quiz.questions.values_list("id", flat=True))
    if not question_ids:
        raise ValueError("This examination has no questions yet.")
    if quiz.randomize_questions:
        random.shuffle(question_ids)
    attempt = ExamAttempt.objects.create(
        quiz=quiz,
        student=student,
        expires_at=timezone.now() + timedelta(minutes=quiz.duration_minutes),
        question_order=question_ids,
    )
    log_action("EXAM", f"Started exam {quiz.title}", student, attempt, request)
    return attempt


def ordered_questions(attempt):
    questions = {question.pk: question for question in attempt.quiz.questions.all()}
    return [questions[pk] for pk in attempt.question_order if pk in questions]


@transaction.atomic
def evaluate_attempt(attempt, answers, request=None):
    """Score every answered question and persist an immutable result record."""
    attempt = ExamAttempt.objects.select_for_update().get(pk=attempt.pk)
    if attempt.status != ExamAttempt.STATUS_IN_PROGRESS:
        raise ValueError("This attempt has already been submitted.")
    if timezone.now() > attempt.expires_at + timedelta(seconds=10):
        attempt.status = ExamAttempt.STATUS_EXPIRED
        attempt.save(update_fields=["status", "updated_at"])
        raise TimeoutError("The examination time has expired.")
    if answers is None:
        answers = {}
    if not isinstance(answers, dict):
        raise ValueError("Answers must be a mapping of question IDs to answer labels.")
    attempt.answers = {str(key): value for key, value in answers.items()}
    attempt.submitted_at = timezone.now()
    attempt.status = ExamAttempt.STATUS_SUBMITTED
    attempt.save(update_fields=["answers", "submitted_at", "status", "updated_at"])

    details = []
    score = 0
    max_score = 0
    correct = wrong = unanswered = 0
    for question in ordered_attempt_questions(attempt):
        answer = attempt.answers.get(str(question.pk))
        answered = answer not in (None, "")
        is_correct = question.is_correct(answer) if answered else False
        max_score += question.points
        if is_correct:
            score += question.points
            correct += 1
        elif answered:
            wrong += 1
        else:
            unanswered += 1
        details.append(
            {
                "question_id": question.pk,
                "question": question.text,
                "answer": answer or None,
                "correct_option": Question.LABELS[question.correct_index] if attempt.quiz.show_answers else None,
                "correct": is_correct,
                "explanation": question.explanation if attempt.quiz.show_answers else "",
                "points": question.points,
                "earned": question.points if is_correct else 0,
                "topic": question.topic,
            }
        )
    percentage = round(score * 100 / max_score, 2) if max_score else 0
    result = ExamResult.objects.create(
        attempt=attempt,
        quiz=attempt.quiz,
        student=attempt.student,
        score=score,
        max_score=max_score,
        percentage=percentage,
        passed=percentage >= attempt.quiz.passing_score,
        correct_count=correct,
        wrong_count=wrong,
        unanswered_count=unanswered,
        details=details,
    )
    log_action("EXAM", f"Submitted exam {attempt.quiz.title}: {percentage}%", attempt.student, result, request)
    notify(
        attempt.student,
        "Examination result ready",
        f"You scored {percentage}% on '{attempt.quiz.title}' - {'passed' if result.passed else 'needs revision'}.",
        "exam",
        attempt.quiz.get_absolute_url(),
    )
    return result


def ordered_attempt_questions(attempt):
    return ordered_questions(attempt)


def weakest_topics(student, limit=3):
    from django.db.models import Avg

    rows = []
    topics = set()
    for result in ExamResult.objects.filter(student=student).select_related("quiz"):
        for detail in result.details:
            topics.add(detail.get("topic", "General"))
    for topic in topics:
        values = []
        for result in ExamResult.objects.filter(student=student):
            for detail in result.details:
                if detail.get("topic") == topic and detail.get("points"):
                    values.append(detail.get("earned", 0) / detail["points"])
        if values:
            rows.append((topic, round(sum(values) / len(values) * 100, 1)))
    rows.sort(key=lambda item: item[1])
    return rows[:limit]
