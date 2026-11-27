from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from apps.assignments.models import Assignment, Submission
from apps.courses.models import Course, CourseModule, Enrollment, Lesson
from apps.courses.video import issue_media_token
from apps.exams.models import Quiz
from apps.exams.services import build_attempt, replace_questions
from apps.users.models import User


class APISecurityTests(TestCase):
    def setUp(self):
        self.student = User.objects.create_user(
            "student@example.com", "SafePassw0rd!42", role="student", first_name="Stu", last_name="Dent"
        )
        self.teacher = User.objects.create_user(
            "teacher@example.com", "SafePassw0rd!42", role="teacher", first_name="Tess", last_name="Mentor"
        )
        self.admin = User.objects.create_superuser("admin@example.com", "SafePassw0rd!42")
        self.client = APIClient()

    def test_api_root_is_public(self):
        response = self.client.get("/api/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("courses", response.data)
        self.assertIn("users", response.data)

    def test_token_login_and_logout_use_email(self):
        response = self.client.post(
            reverse("api-token"), {"username": "student@example.com", "password": "SafePassw0rd!42"}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["email"], self.student.email)
        token = response.data["token"]
        self.assertTrue(Token.objects.filter(user=self.student, key=token).exists())
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
        logout = self.client.post(reverse("api-logout"))
        self.assertEqual(logout.status_code, 200)
        self.assertFalse(Token.objects.filter(user=self.student).exists())

    def test_me_requires_authentication(self):
        anonymous = self.client.get("/api/users/me/")
        self.assertIn(anonymous.status_code, (401, 403))
        self.client.force_authenticate(self.student)
        response = self.client.get("/api/users/me/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["email"], self.student.email)

    def test_user_listing_is_admin_only(self):
        self.client.force_authenticate(self.student)
        self.assertEqual(self.client.get("/api/users/").status_code, 403)
        self.client.force_authenticate(self.teacher)
        self.assertEqual(self.client.get("/api/users/").status_code, 403)
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.get("/api/users/").status_code, 200)

    def test_public_course_list_hides_drafts(self):
        Course.objects.create(title="Published API Course", instructor=self.teacher, status="published")
        Course.objects.create(title="Draft API Course", instructor=self.teacher, status="draft")
        response = self.client.get("/api/courses/")
        self.assertEqual(response.status_code, 200)
        titles = [row["title"] for row in response.data["results"]]
        self.assertIn("Published API Course", titles)
        self.assertNotIn("Draft API Course", titles)

    def test_analytics_endpoint_is_role_scoped(self):
        self.client.force_authenticate(self.student)
        self.assertIn("course_progress", self.client.get("/api/analytics/").data)
        self.client.force_authenticate(self.teacher)
        self.assertIn("course_count", self.client.get("/api/analytics/").data)
        self.client.force_authenticate(self.admin)
        self.assertIn("users_by_role", self.client.get("/api/analytics/").data)

    def test_certificate_verification_endpoint_is_public(self):
        response = self.client.get("/api/certificates/verify/", {"certificate_id": "ES-DOES-NOT-EXIST"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["valid"])
        self.assertIsNone(response.data["certificate"])

    def test_health_endpoint_reports_database(self):
        response = self.client.get(reverse("health-check"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok", "database": "connected"})


class HardeningTests(TestCase):
    def setUp(self):
        self.student = User.objects.create_user("learner@example.com", "SafePassw0rd!42", role="student")
        self.teacher = User.objects.create_user("mentor@example.com", "SafePassw0rd!42", role="teacher")
        self.admin = User.objects.create_superuser("chief@example.com", "SafePassw0rd!42")
        self.course = Course.objects.create(
            title="Secure Course", instructor=self.teacher, status="published", description="Security regression course."
        )
        self.enrollment = Enrollment.objects.create(student=self.student, course=self.course, status="active")
        self.module = CourseModule.objects.create(course=self.course, title="Intro", order=1)
        self.lesson = Lesson.objects.create(
            module=self.module, title="Preview lesson", content="Preview", duration_minutes=5, is_preview=True
        )
        self.client = APIClient()

    def test_self_patch_cannot_escalate_role(self):
        self.client.force_authenticate(self.student)
        response = self.client.patch(
            "/api/users/me/", {"role": "admin", "is_verified": True, "first_name": "Updated"}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        self.student.refresh_from_db()
        self.assertEqual(self.student.role, "student")
        self.assertFalse(self.student.is_verified)
        self.assertFalse(self.student.is_staff)
        self.assertEqual(self.student.first_name, "Updated")

    def test_admin_role_change_revokes_superuser(self):
        target = User.objects.create_superuser("demote@example.com", "SafePassw0rd!42")
        self.client.force_authenticate(self.admin)
        response = self.client.patch(f"/api/users/{target.pk}/", {"role": "teacher"}, format="json")
        self.assertEqual(response.status_code, 200)
        target.refresh_from_db()
        self.assertEqual(target.role, "teacher")
        self.assertFalse(target.is_superuser)
        self.assertFalse(target.is_staff)

    def test_role_admin_can_read_other_users(self):
        role_admin = User.objects.create_user("roleadmin@example.com", "SafePassw0rd!42", role="admin")
        self.client.force_authenticate(role_admin)
        response = self.client.get(f"/api/users/{self.student.pk}/")
        self.assertEqual(response.status_code, 200)

    def test_login_rejects_external_next(self):
        client = Client()
        response = client.post(
            f"{reverse('login')}?next=https://evil.example/steal",
            {"username": "learner@example.com", "password": "SafePassw0rd!42"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("dashboard"))

    def test_protected_media_is_not_served_by_debug_static_route(self):
        with TemporaryDirectory() as media_root:
            protected = Path(media_root) / "protected"
            protected.mkdir()
            (protected / "secret.txt").write_text("secret", encoding="utf-8")
            with override_settings(MEDIA_ROOT=media_root, DEBUG=True):
                response = self.client.get("/media/protected/secret.txt")
        self.assertEqual(response.status_code, 404)

    def test_unknown_certificate_view_redirects_to_verification(self):
        response = self.client.get(reverse("certificate-view", kwargs={"certificate_id": "ES-NOPE"}))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("certificate-verify"))

    def test_ai_endpoint_rejects_non_string_prompt(self):
        self.client.force_authenticate(self.student)
        response = self.client.post("/api/ai/ask/", {"prompt": ["explain"]}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_exam_submit_rejects_non_mapping_answers(self):
        quiz = Quiz.objects.create(course=self.course, title="Secure Quiz", is_published=True, created_by=self.teacher)
        replace_questions(quiz, "What is 1+1? | A) 1 | B) 2 | ANSWER: B")
        attempt = build_attempt(quiz, self.student)
        self.client.force_authenticate(self.student)
        response = self.client.post(f"/api/attempts/{attempt.pk}/submit/", {"answers": ["B"]}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_invalid_question_text_does_not_create_quiz(self):
        self.client.force_authenticate(self.teacher)
        response = self.client.post(
            "/api/quizzes/",
            {
                "course": self.course.pk,
                "title": "Broken Quiz",
                "duration_minutes": 10,
                "passing_score": 60,
                "questions_text": "not-a-question",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Quiz.objects.filter(title="Broken Quiz").exists())

    def test_submission_api_validates_file_extension(self):
        assignment = Assignment.objects.create(
            course=self.course,
            title="Secure Assignment",
            due_date=timezone.now() + timedelta(days=1),
            status="published",
            allowed_extensions=[".pdf"],
            created_by=self.teacher,
        )
        self.client.force_authenticate(self.student)
        response = self.client.post(
            "/api/submissions/",
            {
                "assignment": assignment.pk,
                "file": SimpleUploadedFile("malware.exe", b"payload", content_type="application/octet-stream"),
            },
            format="multipart",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Submission.objects.filter(assignment=assignment, student=self.student).exists())

    def test_progress_api_rejects_lesson_from_another_course(self):
        other_course = Course.objects.create(title="Other Course", instructor=self.teacher, status="published")
        other_module = CourseModule.objects.create(course=other_course, title="Other", order=1)
        other_lesson = Lesson.objects.create(module=other_module, title="Other lesson", content="x", duration_minutes=5)
        self.client.force_authenticate(self.student)
        response = self.client.post(
            "/api/progress/",
            {"enrollment": self.enrollment.pk, "lesson": other_lesson.pk, "completed": True},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_enrolled_student_can_list_course_lessons_via_api(self):
        self.client.force_authenticate(self.student)
        response = self.client.get(f"/api/courses/{self.course.pk}/lessons/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([row["title"] for row in response.data], ["Preview lesson"])

    def test_anonymous_preview_video_token_is_usable(self):
        self.lesson.video_url = "https://example.com/preview-video"
        self.lesson.save(update_fields=["video_url"])
        token = issue_media_token(self.lesson.pk, 0)
        response = self.client.get(reverse("protected-video", kwargs={"token": token}))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, "https://example.com/preview-video")
