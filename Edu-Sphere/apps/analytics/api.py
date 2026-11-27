from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .services import compute_admin_analytics, compute_student_analytics, compute_teacher_analytics


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def analytics_view(request):
    role = getattr(request.user, "role", "")
    if request.user.is_superuser or role == "admin":
        data = compute_admin_analytics()
    elif role == "teacher":
        data = compute_teacher_analytics(request.user)
    else:
        data = compute_student_analytics(request.user)
    return Response(_serializable(data))


def _serializable(value):
    from datetime import date, datetime
    from decimal import Decimal

    from django.db.models import Model, QuerySet

    if isinstance(value, QuerySet):
        return [_serializable(item) for item in value]
    if isinstance(value, Model):
        return {field.attname: _serializable(getattr(value, field.attname)) for field in value._meta.concrete_fields}
    if isinstance(value, dict):
        return {key: _serializable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_serializable(item) for item in value]
    if isinstance(value, (datetime, date, Decimal)):
        return str(value)
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)
