from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.assignments.models import Assignment, Submission
from apps.courses.models import Course, Enrollment
from apps.exams.models import ExamResult, Quiz
from apps.exams.services import build_attempt, evaluate_attempt, replace_questions
from apps.users.models import User
from .models import AIInteraction, LearningRecommendation
from .services import ask_assistant, explain_concept, generate_practice_questions, generate_recommendations, recommend_courses


class AITests(TestCase):
    def setUp(self):
        self.student = User.objects.create_user("student@example.com", "SafePassw0rd!42", role="student")
        self.teacher = User.objects.create_user("teacher@example.com", "SafePassw0rd!42", role="teacher")
        self.course = Course.objects.create(
            title="Python for Data", description="Programming with Python and statistics for data work.",
            instructor=self.teacher, category="Programming", status="published", tags=["python", "data"],
        )
        Enrollment.objects.create(student=self.student, course=self.course)
        quiz = Quiz.objects.create(course=self.course, title="Python check", passing_score=60, is_published=True)
        replace_questions(
            quiz,
            "What is a Python dictionary? | A) a list | B) key-value storage | C) a loop | D) a class | ANSWER: B | TOPIC: Python | POINTS: 4\n"
            "Which keyword defines a function? | A) class | B) def | C) let | D) func | ANSWER: B | TOPIC: Python | POINTS: 2",
        )
        attempt = build_attempt(quiz, self.student)
        evaluate_attempt(attempt, {})
        assignment = Assignment.objects.create(
            course=self.course, title="Data task", due_date=timezone.now() + timedelta(days=2),
            max_points=100, status="published", created_by=self.teacher,
        )
        Submission.objects.create(
            assignment=assignment, student=self.student, text_answer="Draft", status="graded", grade=55
        )
        Course.objects.create(
            title="Statistics Deep Dive", description="Probability and statistical inference for Python developers.",
            category="Statistics", status="published", tags=["statistics", "python"], instructor=self.teacher,
        )

    def test_recommendations_are_generated_from_real_results(self):
        created = generate_recommendations(self.student)
        self.assertTrue(created)
        kinds = set(LearningRecommendation.objects.filter(student=self.student).values_list("kind", flat=True))
        self.assertIn("review", kinds)
        self.assertIn("practice", kinds)
        self.assertIn("resource", kinds)
        self.assertIn("assignment", kinds)
        review = LearningRecommendation.objects.filter(student=self.student, kind="review").first()
        self.assertIn("Python", review.title)

    def test_recommendations_refresh_does_not_duplicate(self):
        generate_recommendations(self.student)
        first = LearningRecommendation.objects.filter(student=self.student).count()
        generate_recommendations(self.student)
        self.assertEqual(LearningRecommendation.objects.filter(student=self.student).count(), first)

    def test_tfidf_ranks_unenrolled_course(self):
        ranked = recommend_courses(self.student)
        self.assertTrue(ranked)
        self.assertEqual(ranked[0]["course"].title, "Statistics Deep Dive")
        self.assertIn("reason", ranked[0])

    def test_explanation_and_practice_generation(self):
        explanation = explain_concept("Python dictionaries", self.student)
        self.assertIn("definition", explanation)
        questions = generate_practice_questions("Python", 3)
        self.assertEqual(len(questions), 3)
        self.assertEqual(questions[0]["correct_label"], "B")

    def test_assistant_intents_and_history(self):
        for prompt in ("Explain algebra", "Generate practice questions on Python", "Recommend a course", "What should I revise?"):
            response = ask_assistant(self.student, prompt)
            self.assertIn("intent", response)
            self.assertTrue(response["answer"])
        self.assertTrue(AIInteraction.objects.filter(user=self.student).exists())

    def test_ask_endpoint_requires_prompt(self):
        self.client.force_login(self.student)
        response = self.client.post(
            reverse("ai-ask"), data='{"prompt":""}', content_type="application/json"
        )
        self.assertEqual(response.status_code, 400)
        response = self.client.post(
            reverse("ai-ask"), data='{"prompt":"Explain calculus"}', content_type="application/json"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["intent"], "explain")
