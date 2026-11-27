from django.urls import path

from . import views

urlpatterns = [
    path("", views.notification_list, name="notification-list"),
    path("unread/", views.unread_count, name="notification-unread"),
    path("read-all/", views.mark_all_read, name="notification-read-all"),
    path("<int:pk>/read/", views.mark_read, name="notification-read"),
]
