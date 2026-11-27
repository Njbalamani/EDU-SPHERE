from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.core.permissions import has_role
from .models import Certificate
from .services import verify_certificate


class CertificateSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source="student.full_name", read_only=True)
    course_title = serializers.CharField(source="course.title", read_only=True)

    class Meta:
        model = Certificate
        fields = (
            "id", "certificate_id", "student", "student_name", "course", "course_title", "issued_at",
            "grade", "pdf", "revoked",
        )
        read_only_fields = fields


class CertificateViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = CertificateSerializer

    def get_queryset(self):
        user = self.request.user
        if has_role(user, "admin"):
            return Certificate.objects.select_related("student", "course")
        if has_role(user, "teacher"):
            return Certificate.objects.filter(course__instructor=user).select_related("student", "course")
        return Certificate.objects.filter(student=user).select_related("student", "course")

    @action(detail=False, methods=["get"], permission_classes=[])
    def verify(self, request):
        result = verify_certificate(request.query_params.get("certificate_id"))
        certificate = result.get("certificate")
        return Response(
            {
                "valid": result["valid"],
                "reason": result.get("reason", ""),
                "certificate": CertificateSerializer(certificate).data if certificate and result["valid"] else None,
            }
        )
