"""Certificate listing, PDF delivery and public verification."""

from django.contrib import messages
from django.http import FileResponse, JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from apps.core.permissions import role_required
from .models import Certificate
from .services import ensure_pdf, verify_certificate


@role_required("student")
def my_certificates(request):
    certificates = Certificate.objects.filter(student=request.user).select_related("course")
    return render(request, "certificates/list.html", {"certificates": certificates})


def certificate_view(request, certificate_id):
    certificate = Certificate.objects.filter(certificate_id=certificate_id).select_related("student", "course").first()
    if not certificate:
        messages.error(request, "Certificate not found.")
        return redirect("certificate-verify")
    if not request.user.is_authenticated or (
        request.user.pk != certificate.student_id and not certificate.course.can_manage(request.user)
    ):
        return verify_page(request, code=certificate.certificate_id, limited=True)
    file = ensure_pdf(certificate)
    return FileResponse(file.open("rb"), content_type="application/pdf")


def certificate_download(request, certificate_id):
    if not request.user.is_authenticated:
        return JsonResponse({"error": "Authentication required."}, status=401)
    certificate = Certificate.objects.filter(certificate_id=certificate_id).select_related("course").first()
    if not certificate or (
        request.user.pk != certificate.student_id and not certificate.course.can_manage(request.user)
    ):
        return JsonResponse({"error": "Certificate not found."}, status=404)
    file = ensure_pdf(certificate)
    response = FileResponse(file.open("rb"), content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{certificate.certificate_id}.pdf"'
    return response


def verify_page(request, code=None, limited=False):
    result = None
    if code:
        result = verify_certificate(code)
    if request.method == "POST":
        result = verify_certificate(request.POST.get("certificate_id"))
    return render(request, "certificates/verify.html", {"result": result, "code": code, "limited": limited})


@require_POST
def verify_api(request):
    code = request.POST.get("certificate_id") or ""
    result = verify_certificate(code)
    certificate = result.get("certificate")
    return JsonResponse(
        {
            "valid": result["valid"],
            "reason": result.get("reason", ""),
            "certificate_id": certificate.certificate_id if certificate else None,
            "student": certificate.student.full_name if certificate and result["valid"] else None,
            "course": certificate.course.title if certificate and result["valid"] else None,
            "issued_at": certificate.issued_at.isoformat() if certificate and result["valid"] else None,
        }
    )
