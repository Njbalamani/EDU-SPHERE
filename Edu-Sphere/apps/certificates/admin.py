from django.contrib import admin

from .models import Certificate
from .services import ensure_pdf


@admin.register(Certificate)
class CertificateAdmin(admin.ModelAdmin):
    list_display = ("certificate_id", "student", "course", "issued_at", "revoked")
    list_filter = ("revoked", "course")
    search_fields = ("certificate_id", "student__email", "course__title")
    actions = ["regenerate_pdf"]

    @admin.action(description="Regenerate selected certificate PDFs")
    def regenerate_pdf(self, request, queryset):
        for certificate in queryset:
            certificate.pdf.delete(save=False)
            certificate.pdf = None
            certificate.save(update_fields=["pdf"])
            ensure_pdf(certificate)
        self.message_user(request, "PDFs regenerated.")
