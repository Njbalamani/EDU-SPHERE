"""Lightweight request-level auditing (mutations only)."""

from .models import AuditLog

AUDIT_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
SKIP_PREFIXES = ("/api/auth/", "/accounts/login/", "/accounts/register/")


class AuditLogMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if (
            request.method in AUDIT_METHODS
            and response.status_code < 400
            and getattr(request, "user", None)
            and request.user.is_authenticated
            and not request.path.startswith(SKIP_PREFIXES)
        ):
            AuditLog.record(
                action="UPDATE" if request.method in {"PUT", "PATCH"} else "CREATE",
                summary=f"{request.method} {request.path}",
                actor=request.user,
                request=request,
            )
        return response
