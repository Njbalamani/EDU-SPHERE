"""Real-time analytics computed directly from learning records (no stored dummy metrics)."""

from collections import Counter, defaultdict
from datetime import datetime, timedelta

from django.db.models import Avg, Count, Q
from django.utils import timezone

from apps.ai.services import student_context
from apps.assignments.models import Assignment, Submission
from apps.certificates.models import Certificate
from apps.core.models import AuditLog
from apps.courses.models import Course, Enrollment, Lesson, LessonProgress
from apps.exams.models import ExamAttempt, ExamResult
from apps.exams.services import weakest_topics
from apps.notifications.models import Notification
from apps.users.models import User


def _week_start(value):
    day = value.date() if isinstance(value, datetime) else value
    return day - timedelta(days=day.weekday())


def compute_student_analytics(student):
    enrollments = student.enrollments.select_related("course").filter(status="active")
    course_progress = []
    total_lessons = 0
    completed_lessons = 0
    for enrollment in enrollments:
        lessons = Lesson.objects.filter(module__course=enrollment.course).count()
        done = LessonProgress.objects.filter(enrollment=enrollment, completed=True).count()
        total_lessons += lessons
        completed_lessons += done
        course_progress.append(
            {
                "course": enrollment.course.title,
                "slug": enrollment.course.slug,
                "percent": enrollment.progress_percent,
                "completed": done,
                "total": lessons,
            }
        )
    overall = round(completed_lessons * 100 / total_lessons, 1) if total_lessons else 0

    grades = Submission.objects.filter(student=student, status="graded")
    grade_rows = []
    for submission in grades.select_related("assignment"):
        maximum = float(submission.assignment.max_points or 100)
        grade_rows.append(
            {
                "assignment": submission.assignment.title,
                "course": submission.assignment.course.title,
                "score": float(submission.grade or 0),
                "max": maximum,
                "percent": round(float(submission.grade or 0) * 100 / maximum, 1) if maximum else 0,
                "graded_at": submission.graded_at,
            }
        )
    average_assignment = round(sum(row["percent"] for row in grade_rows) / len(grade_rows), 1) if grade_rows else 0

    results = ExamResult.objects.filter(student=student).select_related("quiz")
    exam_rows = [
        {
            "quiz": result.quiz.title,
            "score": float(result.score),
            "max": float(result.max_score),
            "percent": float(result.percentage),
            "passed": result.passed,
            "date": result.evaluated_at,
        }
        for result in results[:10]
    ]
    exam_percentages = [float(result.percentage) for result in results]
    average_exam = round(sum(exam_percentages) / len(exam_percentages), 1) if exam_percentages else 0

    weekly = defaultdict(int)
    for record in LessonProgress.objects.filter(enrollment__student=student, completed=True):
        weekly[_week_start(record.completed_at or record.updated_at)] += 1
    for attempt in ExamAttempt.objects.filter(student=student, submitted_at__isnull=False):
        weekly[_week_start(attempt.submitted_at)] += 1
    for submission in Submission.objects.filter(student=student):
        weekly[_week_start(submission.submitted_at)] += 1
    weeks = []
    cursor = _week_start(timezone.now().date()) - timedelta(weeks=7)
    for _ in range(8):
        weeks.append({"label": cursor.strftime("%d %b"), "count": weekly.get(cursor, 0)})
        cursor += timedelta(weeks=1)

    context = student_context(student)
    activity_days = set()
    for model, field in (
        (LessonProgress, "updated_at"),
        (Submission, "submitted_at"),
        (ExamAttempt, "started_at"),
    ):
        filters = {"enrollment__student": student} if model is LessonProgress else {"student": student}
        for value in model.objects.filter(**filters).values_list(field, flat=True):
            if value:
                activity_days.add(value.date() if isinstance(value, datetime) else value)
    streak = 0
    day = timezone.now().date()
    while day in activity_days:
        streak += 1
        day -= timedelta(days=1)

    return {
        "course_progress": course_progress,
        "overall_completion": overall,
        "completed_lessons": completed_lessons,
        "total_lessons": total_lessons,
        "assignments": {
            "graded": len(grade_rows),
            "pending": Submission.objects.filter(student=student, status__in=["submitted", "late"]).count(),
            "average": average_assignment,
            "rows": grade_rows[:8],
        },
        "exams": {
            "attempts": results.count(),
            "average": average_exam,
            "best": max(exam_percentages) if exam_percentages else 0,
            "passed": results.filter(passed=True).count(),
            "rows": exam_rows,
        },
        "weekly_activity": weeks,
        "topic_mastery": [{"topic": topic, "score": score} for topic, score in context["mastery"].items()],
        "learning_gaps": [{"topic": topic, "score": score} for topic, score in context["weak_topics"]],
        "weakest_exam_topics": [{"topic": topic, "score": score} for topic, score in weakest_topics(student)],
        "streak_days": streak,
        "certificates": Certificate.objects.filter(student=student).count(),
        "recommendations": student.recommendations.filter(is_dismissed=False, is_completed=False).count(),
    }


def compute_teacher_analytics(teacher):
    courses = (
        Course.objects.filter(instructor=teacher) | Course.objects.filter(assistant_instructors=teacher)
    ).distinct()
    course_ids = courses.values_list("id", flat=True)
    assignments = Assignment.objects.filter(course_id__in=course_ids)
    submissions = Submission.objects.filter(assignment__in=assignments).select_related("student", "assignment")
    enrolled = Enrollment.objects.filter(course_id__in=course_ids, status="active").count()
    results = ExamResult.objects.filter(quiz__course_id__in=course_ids)
    distribution = Counter()
    for enrollment in Enrollment.objects.filter(course_id__in=course_ids):
        distribution[enrollment.progress_percent // 20 * 20] += 1
    return {
        "course_count": courses.count(),
        "published_courses": courses.filter(status="published").count(),
        "student_count": enrolled,
        "assignment_count": assignments.count(),
        "pending_grading": submissions.filter(status__in=["submitted", "late"]).count(),
        "graded_count": submissions.filter(status="graded").count(),
        "average_grade": round(
            float(submissions.filter(status="graded").aggregate(avg=Avg("grade"))["avg"] or 0), 1
        ),
        "exam_attempts": ExamAttempt.objects.filter(quiz__course_id__in=course_ids).count(),
        "exam_pass_rate": round(results.filter(passed=True).count() * 100 / results.count(), 1) if results.count() else 0,
        "progress_distribution": [
            {"label": f"{key}-{key + 19}%", "count": distribution[key]} for key in sorted(distribution)
        ],
        "courses": [
            {
                "title": course.title,
                "slug": course.slug,
                "students": course.enrolled_count,
                "lessons": course.lesson_count,
                "status": course.status,
            }
            for course in courses.distinct()[:8]
        ],
        "recent_submissions": submissions.order_by("-submitted_at")[:8],
    }


def compute_admin_analytics():
    now = timezone.now()
    return {
        "users_by_role": [
            {"role": role, "count": User.objects.filter(role=role).count()} for role in ("student", "teacher", "admin")
        ],
        "courses_by_status": [
            {"status": status, "count": Course.objects.filter(status=status).count()}
            for status in ("draft", "published", "archived")
        ],
        "enrollments": Enrollment.objects.count(),
        "active_enrollments": Enrollment.objects.filter(status="active").count(),
        "certificates": Certificate.objects.count(),
        "exams_today": ExamAttempt.objects.filter(started_at__date=now.date()).count(),
        "submissions_pending": Submission.objects.filter(status__in=["submitted", "late"]).count(),
        "notifications_sent": Notification.objects.count(),
        "recent_audit": AuditLog.objects.select_related("actor").order_by("-created_at")[:12],
    }
