from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.courses.models import Course, Enrollment
from apps.users.models import User
from .models import ExamResult, Question, Quiz
from .services import build_attempt, evaluate_attempt, ordered_questions, parse_questions, questions_to_text, replace_questions


TEXT = (
    "What is 2 + 2? | A) 3 | B) 4 | C) 5 | D) 6 | ANSWER: B | TOPIC: Arithmetic | POINTS: 2\n"
    "Which is prime? | A) 4 | B) 6 | C) 7 | D) 9 | ANSWER: C | TOPIC: Arithmetic | POINTS: 1"
)


class ExamEngineTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user("teacher@example.com", "SafePassw0rd!42", role="teacher")
        self.student = User.objects.create_user("student@example.com", "SafePassw0rd!42", role="student")
        self.course = Course.objects.create(
            title="Mathematics", description="Numbers.", instructor=self.teacher, status="published"
        )
        self.quiz = Quiz.objects.create(
            course=self.course, title="Arithmetic quiz", duration_minutes=10, passing_score=60,
            is_published=True, created_by=self.teacher, randomize_questions=True,
        )
        replace_questions(self.quiz, TEXT)

    def test_parser_and_serializer_round_trip(self):
        parsed = parse_questions(TEXT)
        self.assertEqual(len(parsed), 2)
        self.assertEqual(parsed[0]["correct_index"], 1)
        self.assertEqual(parsed[0]["topic"], "Arithmetic")
        serialized = questions_to_text(self.quiz)
        self.assertIn("ANSWER: B", serialized)
        self.assertEqual(len(parse_questions(serialized)), 2)

    def test_parser_rejects_missing_answer(self):
        with self.assertRaises(ValueError):
            parse_questions("Question | A) one | B) two")

    def test_attempt_requires_enrollment(self):
        with self.assertRaises(PermissionError):
            build_attempt(self.quiz, self.student)
        Enrollment.objects.create(student=self.student, course=self.course)
        attempt = build_attempt(self.quiz, self.student)
        self.assertEqual(len(attempt.question_order), 2)
        self.assertTrue(attempt.expires_at > timezone.now())

    def test_evaluation_calculates_score_and_history(self):
        Enrollment.objects.create(student=self.student, course=self.course)
        attempt = build_attempt(self.quiz, self.student)
        questions = ordered_questions(attempt)
        answers = {}
        expected_score = 0
        for index, question in enumerate(questions):
            correct_label = Question.LABELS[question.correct_index]
            labels = Question.LABELS[: len(question.options)]
            answer = correct_label if index == 0 else next(label for label in labels if label != correct_label)
            answers[str(question.pk)] = answer
            if index == 0:
                expected_score += question.points
        result = evaluate_attempt(attempt, answers)
        self.assertEqual(result.correct_count, 1)
        self.assertEqual(result.wrong_count, 1)
        self.assertEqual(result.score, expected_score)
        self.assertEqual(result.max_score, 3)
        self.assertEqual(result.percentage, round(expected_score * 100 / 3, 2))
        self.assertEqual(result.passed, expected_score * 100 / 3 >= 60)
        self.assertEqual(ExamResult.objects.filter(student=self.student, quiz=self.quiz).count(), 1)
        attempt.refresh_from_db()
        self.assertEqual(attempt.status, "submitted")

    def test_duplicate_submission_is_rejected(self):
        Enrollment.objects.create(student=self.student, course=self.course)
        attempt = build_attempt(self.quiz, self.student)
        evaluate_attempt(attempt, {})
        with self.assertRaises(ValueError):
            evaluate_attempt(attempt, {})

    def test_attempt_limit_is_enforced(self):
        Enrollment.objects.create(student=self.student, course=self.course)
        for _ in range(self.quiz.max_attempts):
            attempt = build_attempt(self.quiz, self.student)
            evaluate_attempt(attempt, {})
        with self.assertRaises(PermissionError):
            build_attempt(self.quiz, self.student)

    def test_expired_attempt_cannot_be_evaluated(self):
        Enrollment.objects.create(student=self.student, course=self.course)
        attempt = build_attempt(self.quiz, self.student)
        attempt.expires_at = timezone.now() - timedelta(minutes=5)
        attempt.save(update_fields=["expires_at"])
        with self.assertRaises(TimeoutError):
            evaluate_attempt(attempt, {})

    def test_quiz_take_view_accepts_letter_answers(self):
        Enrollment.objects.create(student=self.student, course=self.course)
        attempt = build_attempt(self.quiz, self.student)
        self.client.force_login(self.student)
        response = self.client.get(reverse("quiz-take", kwargs={"attempt_id": attempt.pk}))
        self.assertEqual(response.status_code, 200)
        questions = ordered_questions(attempt)
        payload = {f"answer_{question.pk}": "B" for question in questions}
        response = self.client.post(reverse("quiz-take", kwargs={"attempt_id": attempt.pk}), payload)
        result = ExamResult.objects.get(attempt=attempt)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("exam-result", kwargs={"result_id": result.pk}))
