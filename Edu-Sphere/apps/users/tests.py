from django.test import TestCase
from django.urls import reverse

from .models import StudentProfile, TeacherProfile, User


class RegistrationTests(TestCase):
    def test_student_registration_creates_profile_and_session(self):
        response = self.client.post(
            reverse("register"),
            {
                "first_name": "Ada",
                "last_name": "Lovelace",
                "email": "ada@example.com",
                "role": "student",
                "grade_level": "Year 10",
                "password1": "SafePassw0rd!42",
                "password2": "SafePassw0rd!42",
            },
        )
        self.assertEqual(response.status_code, 302)
        user = User.objects.get(email="ada@example.com")
        self.assertEqual(user.role, "student")
        self.assertTrue(StudentProfile.objects.filter(user=user).exists())
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    def test_teacher_registration_creates_teacher_profile(self):
        response = self.client.post(
            reverse("register"),
            {
                "first_name": "Grace",
                "last_name": "Hopper",
                "email": "grace@example.com",
                "role": "teacher",
                "department": "Computer Science",
                "password1": "SafePassw0rd!42",
                "password2": "SafePassw0rd!42",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(TeacherProfile.objects.filter(user__email="grace@example.com").exists())

    def test_login_with_email(self):
        User.objects.create_user("login@example.com", "SafePassw0rd!42", first_name="Log", last_name="In", role="student")
        response = self.client.post(reverse("login"), {"username": "login@example.com", "password": "SafePassw0rd!42"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("dashboard"))


class RolePermissionTests(TestCase):
    def setUp(self):
        self.student = User.objects.create_user("s@example.com", "SafePassw0rd!42", role="student")
        self.teacher = User.objects.create_user("t@example.com", "SafePassw0rd!42", role="teacher")
        self.admin = User.objects.create_superuser("a@example.com", "SafePassw0rd!42")

    def test_student_cannot_open_course_editor(self):
        self.client.force_login(self.student)
        response = self.client.get(reverse("course-create"))
        self.assertEqual(response.status_code, 403)

    def test_teacher_can_open_course_editor(self):
        self.client.force_login(self.teacher)
        response = self.client.get(reverse("course-create"))
        self.assertEqual(response.status_code, 200)

    def test_only_admin_can_manage_roles(self):
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.get(reverse("user-management")).status_code, 403)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("user-management")).status_code, 200)

    def test_role_change_is_audited(self):
        from apps.core.models import AuditLog

        self.client.force_login(self.admin)
        response = self.client.post(
            reverse("user-management"), {"user_id": self.student.pk, "role": "teacher"}
        )
        self.assertEqual(response.status_code, 302)
        self.student.refresh_from_db()
        self.assertEqual(self.student.role, "teacher")
        self.assertTrue(AuditLog.objects.filter(action="UPDATE", summary__contains="Role changed").exists())
