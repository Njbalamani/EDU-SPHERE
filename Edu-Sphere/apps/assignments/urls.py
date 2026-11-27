from django.urls import path

from . import views

urlpatterns = [
    path("", views.assignment_list, name="assignment-list"),
    path("new/", views.assignment_form, name="assignment-create"),
    path("<int:pk>/", views.assignment_detail, name="assignment-detail"),
    path("<int:pk>/edit/", views.assignment_form, name="assignment-edit"),
    path("<int:pk>/submit/", views.submit_assignment, name="assignment-submit"),
    path("<int:pk>/grade/", views.grade_submission, name="submission-grade"),
]
