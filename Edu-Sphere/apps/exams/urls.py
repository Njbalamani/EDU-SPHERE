from django.urls import path

from . import views

urlpatterns = [
    path("", views.quiz_list, name="quiz-list"),
    path("new/", views.quiz_form, name="quiz-create"),
    path("history/", views.exam_history, name="exam-history"),
    path("<int:pk>/", views.quiz_detail, name="quiz-detail"),
    path("<int:pk>/edit/", views.quiz_form, name="quiz-edit"),
    path("<int:pk>/start/", views.quiz_start, name="quiz-start"),
    path("attempt/<int:attempt_id>/", views.quiz_take, name="quiz-take"),
    path("result/<int:result_id>/", views.exam_result, name="exam-result"),
]
