from django.test import TestCase
from django.urls import reverse

from apps.certificates.models import Certificate
from apps.users.models import User
from .models import Course, CourseModule, Enrollment, Lesson, LessonProgress


class CourseWorkflowTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user("teacher@example.com", "SafePassw0rd!42", role="teacher")
        self.student = User.objects.create_user("student@example.com", "SafePassw0rd!42", role="student")
        self.course = Course.objects.create(
            title="Python Foundations",
            description="Learn Python step by step.",
            instructor=self.teacher,
            category="Programming",
            status="published",
        )
        self.module = CourseModule.objects.create(course=self.course, title="Basics", order=1)
        self.lesson = Lesson.objects.create(module=self.module, title="Variables", duration_minutes=10, order=1)

    def test_teacher_can_create_course_through_form(self):
        self.client.force_login(self.teacher)
        response = self.client.post(
            reverse("course-create"),
            {
                "title": "Data Structures",
                "slug": "",
                "description": "Arrays, stacks and queues.",
                "category": "Computer Science",
                "level": "beginner",
                "language": "English",
                "duration_hours": 8,
                "status": "published",
                "tags_text": "python, data",
            },
        )
        self.assertEqual(response.status_code, 302)
        course = Course.objects.get(title="Data Structures")
        self.assertEqual(course.slug, "data-structures")
        self.assertEqual(course.instructor, self.teacher)
        self.assertEqual(course.tags, ["python", "data"])

    def test_student_enrollment_is_recorded(self):
        self.client.force_login(self.student)
        response = self.client.post(reverse("course-enroll", kwargs={"slug": self.course.slug}))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Enrollment.objects.filter(student=self.student, course=self.course, status="active").exists())

    def test_lesson_progress_marks_complete_and_issues_certificate(self):
        enrollment = Enrollment.objects.create(student=self.student, course=self.course)
        self.client.force_login(self.student)
        url = reverse("lesson-progress", kwargs={"lesson_id": self.lesson.pk})
        response = self.client.post(
            url,
            {"watched_seconds": 600, "position": 600, "completed": "true"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["completed"])
        self.assertEqual(data["course_progress"], 100)
        self.assertTrue(LessonProgress.objects.get(enrollment=enrollment, lesson=self.lesson).completed)
        self.assertTrue(Certificate.objects.filter(student=self.student, course=self.course).exists())

    def test_unenrolled_user_cannot_watch_private_lesson(self):
        self.client.force_login(self.student)
        url = reverse("lesson-view", kwargs={"slug": self.course.slug, "lesson_slug": self.lesson.slug, "lesson_id": self.lesson.pk})
        response = self.client.get(url)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("course-detail", kwargs={"slug": self.course.slug}))

    def test_only_teacher_can_edit_own_course(self):
        other = User.objects.create_user("other@example.com", "SafePassw0rd!42", role="teacher")
        self.client.force_login(other)
        response = self.client.get(reverse("course-edit", kwargs={"slug": self.course.slug}))
        self.assertEqual(response.status_code, 403)

    def test_protected_video_rejects_invalid_token(self):
        self.client.force_login(self.student)
        response = self.client.get(reverse("protected-video", kwargs={"token": "invalid-token"}))
        self.assertEqual(response.status_code, 403)
