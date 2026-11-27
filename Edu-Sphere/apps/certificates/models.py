"""Course completion certificates with unique IDs and PDF storage."""

from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone

from apps.core.models import TimeStampedModel


def certificate_pdf_path(instance, filename):
    return f"certificates/{instance.certificate_id}.pdf"


class Certificate(TimeStampedModel):
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="certificates")
    course = models.ForeignKey("courses.Course", on_delete=models.CASCADE, related_name="certificates")
    certificate_id = models.CharField(max_length=40, unique=True, db_index=True)
    issued_at = models.DateTimeField(default=timezone.now)
    grade = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    pdf = models.FileField(upload_to=certificate_pdf_path, blank=True, null=True)
    revoked = models.BooleanField(default=False)

    class Meta:
        ordering = ["-issued_at"]

    def __str__(self):
        return f"{self.certificate_id} - {self.student.email}"

    def get_absolute_url(self):
        return reverse("certificate-view", kwargs={"certificate_id": self.certificate_id})
