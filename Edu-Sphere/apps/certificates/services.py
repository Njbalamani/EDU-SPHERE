"""Certificate issuance, unique IDs and premium PDF rendering."""

import io
import uuid

from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone

from apps.core.audit import log_action
from .models import Certificate


def generate_certificate_id():
    return f"ES-{timezone.now().year}-{uuid.uuid4().hex[:10].upper()}"


def render_certificate_pdf(certificate):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import landscape, A4
    from reportlab.lib.utils import simpleSplit
    from reportlab.pdfgen import canvas

    width, height = landscape(A4)
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=(width, height))
    navy = colors.HexColor("#070b18")
    gold = colors.HexColor("#d9b46a")
    silver = colors.HexColor("#d8e0ea")

    pdf.setFillColor(navy)
    pdf.rect(0, 0, width, height, fill=1, stroke=0)
    pdf.setStrokeColor(gold)
    pdf.setLineWidth(2)
    pdf.rect(24, 24, width - 48, height - 48, fill=0, stroke=1)
    pdf.setLineWidth(0.6)
    pdf.rect(34, 34, width - 68, height - 68, fill=0, stroke=1)

    pdf.setFillColor(gold)
    pdf.setFont("Helvetica-Bold", 15)
    pdf.drawCentredString(width / 2, height - 105, "EDUSPHERE")
    pdf.setFillColor(silver)
    pdf.setFont("Helvetica", 11)
    pdf.drawCentredString(width / 2, height - 128, "CERTIFICATE OF COMPLETION")

    pdf.setFillColor(silver)
    pdf.setFont("Helvetica", 12)
    pdf.drawCentredString(width / 2, height - 185, "This certifies that")
    pdf.setFillColor(colors.white)
    pdf.setFont("Helvetica-Bold", 30)
    pdf.drawCentredString(width / 2, height - 230, certificate.student.full_name[:48])
    pdf.setFillColor(silver)
    pdf.setFont("Helvetica", 12)
    pdf.drawCentredString(width / 2, height - 268, "has successfully completed all required learning activities for")

    pdf.setFillColor(gold)
    pdf.setFont("Helvetica-Bold", 20)
    for index, line in enumerate(simpleSplit(certificate.course.title, "Helvetica-Bold", 20, width - 140)):
        pdf.drawCentredString(width / 2, height - 315 - index * 26, line)

    pdf.setFillColor(silver)
    pdf.setFont("Helvetica", 11)
    pdf.drawCentredString(
        width / 2,
        120,
        f"Issued {timezone.localtime(certificate.issued_at):%d %B %Y}  |  Certificate ID: {certificate.certificate_id}",
    )
    pdf.setStrokeColor(gold)
    pdf.line(width / 2 - 160, 165, width / 2 + 160, 165)
    pdf.setFont("Helvetica", 10)
    pdf.drawCentredString(width / 2, 150, "Authorised signature - EduSphere Registrar")
    pdf.setFont("Helvetica", 8)
    pdf.drawCentredString(width / 2, 68, "Verify this certificate at /certificates/verify/")

    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def ensure_pdf(certificate):
    if certificate.pdf and certificate.pdf.name:
        return certificate.pdf
    content = render_certificate_pdf(certificate)
    certificate.pdf.save(f"{certificate.certificate_id}.pdf", ContentFile(content), save=True)
    return certificate.pdf


@transaction.atomic
def issue_certificate(enrollment, actor=None, request=None):
    """Issue one certificate when every lesson in the course is complete."""
    if enrollment.progress_percent < 100:
        return None
    certificate, created = Certificate.objects.get_or_create(
        student=enrollment.student,
        course=enrollment.course,
        defaults={
            "certificate_id": generate_certificate_id(),
            "issued_at": timezone.now(),
            "grade": None,
        },
    )
    if created:
        ensure_pdf(certificate)
        log_action(
            "CERTIFICATE",
            f"Certificate {certificate.certificate_id} issued for {enrollment.course.title}",
            actor or enrollment.student,
            certificate,
            request,
        )
        from apps.notifications.services import notify

        notify(
            enrollment.student,
            "Certificate earned",
            f"You completed '{enrollment.course.title}'. Your certificate ID is {certificate.certificate_id}.",
            "course",
            certificate.get_absolute_url(),
        )
    return certificate


def verify_certificate(certificate_id):
    certificate = Certificate.objects.select_related("student", "course").filter(
        certificate_id=(certificate_id or "").strip().upper()
    ).first()
    if not certificate:
        return {"valid": False, "reason": "No certificate matches that ID."}
    if certificate.revoked:
        return {"valid": False, "reason": "This certificate has been revoked.", "certificate": certificate}
    return {"valid": True, "certificate": certificate}
