from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.courses.models import Course, Enrollment
from apps.notifications.models import Notification
from apps.users.models import User
from .models import Assignment, Submission


class AssignmentTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user("teacher@example.com", "SafePassw0rd!42", role="teacher")
        self.student = User.objects.create_user("student@example.com", "SafePassw0rd!42", role="student")
        self.course = Course.objects.create(
            title="Research Methods", description="Research practice.", instructor=self.teacher, status="published"
        )
        Enrollment.objects.create(student=self.student, course=self.course)
        self.assignment = Assignment.objects.create(
            course=self.course,
            title="Literature review",
            description="Summarise three sources.",
            due_date=timezone.now() + timedelta(days=3),
            max_points=50,
            status="published",
            created_by=self.teacher,
            allowed_extensions=[".pdf", ".txt"],
        )

    def test_student_submits_assignment_with_file(self):
        self.client.force_login(self.student)
        file = SimpleUploadedFile("notes.txt", b"My literature review.", content_type="text/plain")
        response = self.client.post(
            reverse("assignment-submit", kwargs={"pk": self.assignment.pk}),
            {"file": file, "text_answer": ""},
        )
        self.assertEqual(response.status_code, 302)
        submission = Submission.objects.get(student=self.student, assignment=self.assignment)
        self.assertEqual(submission.status, "submitted")
        self.assertTrue(submission.file.name.startswith("protected/submissions/"))
        self.assertTrue(Notification.objects.filter(recipient=self.student, title="Submission received").exists())

    def test_teacher_grades_and_notifies_student(self):
        submission = Submission.objects.create(
            assignment=self.assignment, student=self.student, text_answer="My answer", status="submitted"
        )
        self.client.force_login(self.teacher)
        response = self.client.post(
            reverse("submission-grade", kwargs={"pk": submission.pk}),
            {"grade": "42", "feedback": "Strong analysis."},
        )
        self.assertEqual(response.status_code, 302)
        submission.refresh_from_db()
        self.assertEqual(str(submission.grade), "42.00")
        self.assertEqual(submission.status, "graded")
        self.assertEqual(submission.percentage, 84.0)
        self.assertTrue(Notification.objects.filter(recipient=self.student, title="Feedback received").exists())

    def test_student_cannot_grade_submission(self):
        submission = Submission.objects.create(assignment=self.assignment, student=self.student, text_answer="Answer")
        self.client.force_login(self.student)
        response = self.client.post(
            reverse("submission-grade", kwargs={"pk": submission.pk}), {"grade": "100", "feedback": ""}
        )
        self.assertEqual(response.status_code, 403)
        submission.refresh_from_db()
        self.assertIsNone(submission.grade)

    def test_grade_cannot_exceed_maximum(self):
        submission = Submission.objects.create(assignment=self.assignment, student=self.student, text_answer="Answer")
        self.client.force_login(self.teacher)
        self.client.post(reverse("submission-grade", kwargs={"pk": submission.pk}), {"grade": "500", "feedback": ""})
        submission.refresh_from_db()
        self.assertIsNone(submission.grade)
