"""Idempotent demo data loader for local evaluation and onboarding."""

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from apps.ai.services import generate_recommendations
from apps.assignments.models import Assignment, Submission
from apps.certificates.services import issue_certificate
from apps.courses.models import Course, CourseModule, Enrollment, Lesson, LessonProgress
from apps.exams.models import ExamResult, Quiz
from apps.exams.services import evaluate_attempt, build_attempt, replace_questions
from apps.users.models import User

PASSWORD = "EduSphere@2026"


class Command(BaseCommand):
    help = "Create sample courses, modules, lessons, assignments, exams and authentic progress data."

    def _seed_lessons(self, course, structure):
        for order, (module_title, lessons) in enumerate(structure, start=1):
            module, _ = CourseModule.objects.get_or_create(
                course=course, title=module_title, defaults={"description": f"{module_title} learning block.", "order": order}
            )
            for index, (title, content) in enumerate(lessons, start=1):
                slug = slugify(title)
                Lesson.objects.filter(module=module, title=title).exclude(slug=slug).update(slug=slug)
                Lesson.objects.get_or_create(
                    module=module,
                    slug=slug,
                    defaults={"title": title, "content": content, "duration_minutes": 8 + index * 2, "order": index},
                )

    @transaction.atomic
    def handle(self, *args, **options):
        admin, _ = User.objects.get_or_create(
            email="admin@edusphere.local",
            defaults={"first_name": "Avery", "last_name": "Admin", "role": "admin", "is_staff": True, "is_superuser": True},
        )
        teacher, _ = User.objects.get_or_create(
            email="teacher@edusphere.local",
            defaults={"first_name": "Maya", "last_name": "Mentor", "role": "teacher"},
        )
        student, _ = User.objects.get_or_create(
            email="student@edusphere.local",
            defaults={"first_name": "Sam", "last_name": "Scholar", "role": "student"},
        )
        student2, _ = User.objects.get_or_create(
            email="student2@edusphere.local",
            defaults={"first_name": "Riya", "last_name": "Learner", "role": "student"},
        )
        for user in (admin, teacher, student, student2):
            if not user.has_usable_password():
                user.set_password(PASSWORD)
            elif not user.check_password(PASSWORD):
                user.set_password(PASSWORD)
            user.save()

        python_course, _ = Course.objects.get_or_create(
            slug="foundations-of-python-programming",
            defaults={
                "title": "Foundations of Python Programming",
                "description": "A structured introduction to Python: syntax, control flow, functions and the data structures behind real applications.",
                "instructor": teacher,
                "category": "Programming",
                "level": "beginner",
                "duration_hours": 12,
                "status": "published",
                "featured": True,
                "tags": ["python", "coding", "problem solving"],
            },
        )
        stats_course, _ = Course.objects.get_or_create(
            slug="applied-statistics-for-decision-making",
            defaults={
                "title": "Applied Statistics for Decision Making",
                "description": "Learn descriptive statistics, probability and inference through practical decision-making scenarios.",
                "instructor": teacher,
                "category": "Mathematics",
                "level": "intermediate",
                "duration_hours": 9,
                "status": "published",
                "tags": ["statistics", "probability", "data"],
            },
        )
        calculus_course, _ = Course.objects.get_or_create(
            slug="calculus-foundations",
            defaults={
                "title": "Calculus Foundations",
                "description": "Derivatives, limits and integrals explained through clear worked examples.",
                "instructor": teacher,
                "category": "Mathematics",
                "level": "advanced",
                "duration_hours": 10,
                "status": "draft",
                "tags": ["calculus", "limits", "derivatives"],
            },
        )

        self._seed_lessons(
            python_course,
            [
                ("Python essentials", [
                    ("Variables and data types", "Variables hold values. Explore strings, integers, floats and booleans with small experiments."),
                    ("Operators and expressions", "Arithmetic, comparison and logical operators combine values into meaningful expressions."),
                    ("Control flow", "Use conditionals and loops to make decisions and repeat work safely."),
                ]),
                ("Functions and data structures", [
                    ("Writing reusable functions", "Functions accept parameters, return values and make programs easier to test."),
                    ("Lists and dictionaries", "Store ordered collections and key-value records, then transform them with loops."),
                ]),
            ],
        )
        self._seed_lessons(
            stats_course,
            [
                ("Descriptive statistics", [
                    ("Mean, median and mode", "Compare three measures of centre and understand when each is appropriate."),
                    ("Probability basics", "Calculate simple event probabilities and reason about independent events."),
                ]),
            ],
        )
        self._seed_lessons(
            calculus_course,
            [("Limits and continuity", [("Understanding limits", "A limit describes the value a function approaches as its input approaches a point.")])],
        )

        for learner in (student, student2):
            Enrollment.objects.get_or_create(student=learner, course=python_course)
        Enrollment.objects.get_or_create(student=student, course=stats_course)

        python_enrollment = Enrollment.objects.get(student=student, course=python_course)
        for lesson in Lesson.objects.filter(module__course=python_course).order_by("order", "created_at")[:3]:
            record, _ = LessonProgress.objects.get_or_create(enrollment=python_enrollment, lesson=lesson)
            record.mark_complete()

        stats_enrollment = Enrollment.objects.get(student=student, course=stats_course)
        for lesson in Lesson.objects.filter(module__course=stats_course):
            record, _ = LessonProgress.objects.get_or_create(enrollment=stats_enrollment, lesson=lesson)
            record.mark_complete()
        issue_certificate(stats_enrollment, actor=teacher)

        assignment, _ = Assignment.objects.get_or_create(
            title="Python fundamentals task",
            course=python_course,
            defaults={
                "description": "Write a small program that uses functions and a dictionary.",
                "instructions": "Submit a short written solution or a PDF with your code and explanation.",
                "due_date": timezone.now() + timedelta(days=7),
                "max_points": 100,
                "status": "published",
                "created_by": teacher,
                "allowed_extensions": [".pdf", ".docx", ".zip", ".txt"],
            },
        )
        submission, created = Submission.objects.get_or_create(
            assignment=assignment,
            student=student,
            defaults={"text_answer": "I defined a function that counts word frequencies using a dictionary."},
        )
        if created or submission.grade is None:
            submission.grade = 88
            submission.feedback = "Clear solution. Add input validation for empty strings next time."
            submission.status = "graded"
            submission.graded_by = teacher
            submission.graded_at = timezone.now()
            submission.save()

        python_quiz, _ = Quiz.objects.get_or_create(
            slug="python-fundamentals-quiz",
            defaults={
                "course": python_course, "title": "Python fundamentals quiz", "description": "Objective check of core Python concepts.",
                "duration_minutes": 15, "passing_score": 60, "max_attempts": 3, "randomize_questions": True,
                "is_published": True, "created_by": teacher,
            },
        )
        if not python_quiz.questions.exists():
            replace_questions(
                python_quiz,
                "Which Python type stores key-value pairs? | A) list | B) dict | C) set | D) tuple | ANSWER: B | TOPIC: Python | POINTS: 2\n"
                "What does def define? | A) a class | B) a variable | C) a function | D) a loop | ANSWER: C | TOPIC: Python | POINTS: 1\n"
                "Which operator checks equality? | A) = | B) == | C) != | D) += | ANSWER: B | TOPIC: Python | POINTS: 1\n"
                "Which loop repeats a known number of times? | A) for | B) while | C) break | D) pass | ANSWER: A | TOPIC: Python | POINTS: 1",
            )
        if not ExamResult.objects.filter(quiz=python_quiz, student=student).exists():
            attempt = build_attempt(python_quiz, student)
            answers = {str(question.pk): "A" for question in python_quiz.questions.all()}
            correct = {str(question.pk): question.options and "ABCD"[question.correct_index] for question in python_quiz.questions.all()}
            answers.update(correct)
            evaluate_attempt(attempt, answers)

        stats_quiz, _ = Quiz.objects.get_or_create(
            slug="statistics-checkpoint",
            defaults={
                "course": stats_course, "title": "Statistics checkpoint", "description": "Short check on descriptive statistics and probability.",
                "duration_minutes": 10, "passing_score": 60, "max_attempts": 2, "is_published": True, "created_by": teacher,
            },
        )
        if not stats_quiz.questions.exists():
            replace_questions(
                stats_quiz,
                "For [2,3,3,8], which value is the median? | A) 2 | B) 3 | C) 4 | D) 8 | ANSWER: B | TOPIC: Statistics | POINTS: 2\n"
                "Which measure is affected by outliers? | A) median | B) mean | C) mode | D) none | ANSWER: B | TOPIC: Statistics | POINTS: 1",
            )
        generate_recommendations(student)
        generate_recommendations(student2)

        self.stdout.write(self.style.SUCCESS("EduSphere demo data ready. Sign in with student@edusphere.local / " + PASSWORD))
