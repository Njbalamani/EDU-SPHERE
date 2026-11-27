from django.test import TestCase
from django.urls import reverse

from apps.courses.models import Course, CourseModule, Enrollment, Lesson, LessonProgress
from apps.users.models import User
from .models import Certificate
from .services import ensure_pdf, issue_certificate, verify_certificate


class CertificateTests(TestCase):
    def setUp(self):
        self.student = User.objects.create_user("student@example.com", "SafePassw0rd!42", first_name="Nova", last_name="Kim", role="student")
        self.course = Course.objects.create(title="Design Thinking", description="Design basics.", status="published")
        module = CourseModule.objects.create(course=self.course, title="Intro")
        self.lesson = Lesson.objects.create(module=module, title="Empathy", duration_minutes=5)
        self.enrollment = Enrollment.objects.create(student=self.student, course=self.course)

    def test_certificate_requires_full_completion(self):
        self.assertIsNone(issue_certificate(self.enrollment))
        self.assertFalse(Certificate.objects.exists())

    def test_certificate_generation_id_and_pdf(self):
        progress = LessonProgress.objects.create(enrollment=self.enrollment, lesson=self.lesson, completed=True)
        certificate = issue_certificate(self.enrollment)
        self.assertIsNotNone(certificate)
        self.assertTrue(certificate.certificate_id.startswith("ES-"))
        self.assertTrue(len(set(Certificate.objects.values_list("certificate_id", flat=True))) == 1)
        ensure_pdf(certificate)
        certificate.refresh_from_db()
        self.assertTrue(certificate.pdf.name.endswith(".pdf"))
        self.assertTrue(certificate.pdf.size > 0)

    def test_issuance_is_idempotent(self):
        LessonProgress.objects.create(enrollment=self.enrollment, lesson=self.lesson, completed=True)
        first = issue_certificate(self.enrollment)
        second = issue_certificate(self.enrollment)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(Certificate.objects.count(), 1)

    def test_verification_endpoint(self):
        LessonProgress.objects.create(enrollment=self.enrollment, lesson=self.lesson, completed=True)
        certificate = issue_certificate(self.enrollment)
        valid = verify_certificate(certificate.certificate_id.lower())
        self.assertTrue(valid["valid"])
        self.assertFalse(verify_certificate("ES-0000-NOPE")["valid"])
        response = self.client.post(
            reverse("certificate-verify-api"), {"certificate_id": certificate.certificate_id}
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["valid"])
        self.assertEqual(response.json()["course"], "Design Thinking")

    def test_pdf_download_requires_owner(self):
        LessonProgress.objects.create(enrollment=self.enrollment, lesson=self.lesson, completed=True)
        certificate = issue_certificate(self.enrollment)
        response = self.client.get(reverse("certificate-download", kwargs={"certificate_id": certificate.certificate_id}))
        self.assertEqual(response.status_code, 401)
        self.client.force_login(self.student)
        response = self.client.get(reverse("certificate-download", kwargs={"certificate_id": certificate.certificate_id}))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
