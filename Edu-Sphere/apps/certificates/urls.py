from django.urls import path

from . import views

urlpatterns = [
    path("", views.my_certificates, name="my-certificates"),
    path("verify/", views.verify_page, name="certificate-verify"),
    path("verify/api/", views.verify_api, name="certificate-verify-api"),
    path("view/<str:certificate_id>/", views.certificate_view, name="certificate-view"),
    path("download/<str:certificate_id>/", views.certificate_download, name="certificate-download"),
]
