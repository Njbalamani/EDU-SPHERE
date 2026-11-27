from django.urls import path

from . import views

urlpatterns = [
    path("", views.course_list, name="course-list"),
    path("new/", views.course_form, name="course-create"),
    path("<slug:slug>/", views.course_detail, name="course-detail"),
    path("<slug:slug>/edit/", views.course_form, name="course-edit"),
    path("<slug:slug>/publish/", views.toggle_publish, name="course-publish"),
    path("<slug:slug>/enroll/", views.enroll, name="course-enroll"),
    path("<slug:slug>/lesson/<slug:lesson_slug>/<int:lesson_id>/", views.lesson_view, name="lesson-view"),
    path("lesson/<int:lesson_id>/progress/", views.update_progress, name="lesson-progress"),
    path("<slug:slug>/lesson/new/", views.lesson_form, name="lesson-create"),
    path("<slug:slug>/lesson/<int:lesson_id>/edit/", views.lesson_form, name="lesson-edit"),
    path("lesson/<int:lesson_id>/attachment/", views.attachment_upload, name="attachment-upload"),
]
