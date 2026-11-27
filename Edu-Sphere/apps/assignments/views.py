"""Assignment views for submission and teacher grading workflows."""

from django.contrib import messages
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.core.audit import log_action
from apps.core.permissions import has_role, role_required
from apps.notifications.services import notify, notify_many
from apps.users.models import User
from .forms import AssignmentForm, GradeForm, SubmissionForm
from .models import Assignment, Submission


def _visible_assignments(user):
    if has_role(user, "admin"):
        return Assignment.objects.select_related("course").all()
    if has_role(user, "teacher"):
        return Assignment.objects.filter(
            Q(course__instructor=user) | Q(course__assistant_instructors=user)
        ).select_related("course")
    return Assignment.objects.filter(
        status=Assignment.STATUS_PUBLISHED,
        course__enrollments__student=user,
        course__enrollments__status="active",
    ).select_related("course").distinct()


def assignment_list(request):
    return render(request, "assignments/list.html", {"assignments": _visible_assignments(request.user)})


def assignment_detail(request, pk):
    assignment = get_object_or_404(Assignment.objects.select_related("course", "created_by"), pk=pk)
    if not request.user.is_authenticated:
        return redirect("login")
    manageable = assignment.course.can_manage(request.user)
    enrolled = assignment.course.enrollments.filter(student=request.user, status="active").exists()
    if not manageable and not (assignment.is_open and enrolled) and not has_role(request.user, "admin"):
        messages.error(request, "This assignment is not available to you.")
        return redirect("assignment-list")
    submission = Submission.objects.filter(assignment=assignment, student=request.user).first()
    submissions = (
        assignment.submissions.select_related("student").order_by("-submitted_at") if manageable else []
    )
    submission_form = SubmissionForm(assignment=assignment) if (enrolled or has_role(request.user, "student")) else None
    grade_form = GradeForm(instance=submission, maximum=assignment.max_points) if submission and manageable else None
    return render(
        request,
        "assignments/detail.html",
        {
            "assignment": assignment,
            "submission": submission,
            "submission_form": submission_form,
            "grade_form": grade_form,
            "submissions": submissions,
            "manageable": manageable,
            "can_submit": enrolled and not (submission and submission.status == Submission.STATUS_GRADED),
        },
    )


@role_required("teacher", "admin")
def assignment_form(request, pk=None):
    assignment = get_object_or_404(Assignment, pk=pk) if pk else None
    if assignment and not assignment.course.can_manage(request.user):
        messages.error(request, "You cannot edit this assignment.")
        return redirect("assignment-list")
    if request.method == "POST":
        form = AssignmentForm(request.POST, request.FILES, instance=assignment, user=request.user)
        if form.is_valid():
            saved = form.save(commit=False)
            if not saved.created_by_id:
                saved.created_by = request.user
            saved.save()
            saved.clean()
            log_action("CREATE" if not assignment else "UPDATE", f"Assignment {saved.title}", request.user, saved, request)
            if saved.status == Assignment.STATUS_PUBLISHED and not assignment:
                recipients = User.objects.filter(
                    enrollments__course=saved.course, enrollments__status="active", role="student"
                )
                notify_many(
                    recipients,
                    "New assignment",
                    f"'{saved.title}' is due {timezone.localtime(saved.due_date):%d %b %Y, %H:%M}.",
                    "assignment",
                    saved.get_absolute_url(),
                )
            messages.success(request, "Assignment saved.")
            return redirect("assignment-detail", pk=saved.pk)
        messages.error(request, "Please correct the errors below.")
    else:
        form = AssignmentForm(instance=assignment, user=request.user)
    return render(request, "assignments/form.html", {"form": form, "assignment": assignment})


@role_required("student")
@require_POST
def submit_assignment(request, pk):
    assignment = get_object_or_404(Assignment, pk=pk, status=Assignment.STATUS_PUBLISHED)
    enrolled = assignment.course.enrollments.filter(student=request.user, status="active").exists()
    if not enrolled:
        messages.error(request, "You must be enrolled to submit this assignment.")
        return redirect("assignment-detail", pk=pk)
    submission = Submission.objects.filter(assignment=assignment, student=request.user).first()
    if submission and submission.status == Submission.STATUS_GRADED:
        messages.info(request, "This assignment has already been graded.")
        return redirect("assignment-detail", pk=pk)
    form = SubmissionForm(request.POST, request.FILES, instance=submission, assignment=assignment)
    if form.is_valid():
        saved = form.save(commit=False)
        saved.assignment = assignment
        saved.student = request.user
        saved.status = Submission.STATUS_LATE if assignment.is_past_due else Submission.STATUS_SUBMITTED
        saved.grade = None
        saved.feedback = ""
        saved.save()
        log_action("SUBMIT", f"Submitted {assignment.title}", request.user, saved, request)
        notify(
            request.user,
            "Submission received",
            f"Your work for '{assignment.title}' was submitted successfully.",
            "assignment",
            assignment.get_absolute_url(),
        )
        messages.success(request, "Assignment submitted successfully.")
        return redirect("assignment-detail", pk=pk)
    messages.error(request, "Submission failed: " + " ".join(form.errors.as_text().split("\n")))
    return redirect("assignment-detail", pk=pk)


@role_required("teacher", "admin")
@require_POST
def grade_submission(request, pk):
    submission = get_object_or_404(Submission.objects.select_related("assignment", "student"), pk=pk)
    if not submission.assignment.course.can_manage(request.user):
        messages.error(request, "You cannot grade this submission.")
        return redirect("assignment-list")
    form = GradeForm(request.POST, instance=submission, maximum=submission.assignment.max_points)
    if form.is_valid():
        graded = form.save(commit=False)
        graded.status = Submission.STATUS_GRADED
        graded.graded_by = request.user
        graded.graded_at = timezone.now()
        graded.save(update_fields=["grade", "feedback", "status", "graded_by", "graded_at", "updated_at"])
        log_action("GRADE", f"Graded {submission.assignment.title} for {submission.student.email}", request.user, graded, request)
        notify(
            submission.student,
            "Feedback received",
            f"Your submission for '{submission.assignment.title}' was graded: {graded.grade}/{submission.assignment.max_points}.",
            "feedback",
            submission.assignment.get_absolute_url(),
        )
        messages.success(request, "Grade and feedback saved.")
    else:
        messages.error(request, "Invalid grade: " + " ".join(form.errors.as_text().split("\n")))
    return redirect("assignment-detail", pk=submission.assignment_id)
