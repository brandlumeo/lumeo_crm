"""
Custom JWT authentication that reads tokens from HttpOnly cookies.
Falls back to the Authorization: Bearer header for API clients / mobile apps.
"""
from rest_framework.exceptions import PermissionDenied
from rest_framework_simplejwt.authentication import JWTAuthentication

COOKIE_ACCESS_TOKEN_NAME = "lumeo_access"


def apply_active_workspace(request, user, validated_token):
    """Activate the JWT-scoped or header-scoped workspace for this request."""
    if user is None or (validated_token and validated_token.get("imp")):
        return
    requested_company_id = (
        request.META.get("HTTP_X_WORKSPACE_ID")
        or (validated_token.get("active_company_id") if validated_token else None)
    )
    if not requested_company_id:
        return
    resolved = user.resolve_workspace(requested_company_id)
    if resolved is None:
        raise PermissionDenied("You do not have access to this workspace.")
    company, role = resolved
    user.activate_workspace(company, role)


class CookieJWTAuthentication(JWTAuthentication):
    """
    Reads the JWT access token from an HttpOnly cookie first.
    Falls back to the standard Authorization: Bearer header so that
    API clients (Postman, mobile apps) keep working unchanged.
    """

    def authenticate(self, request):
        raw_token = request.COOKIES.get(COOKIE_ACCESS_TOKEN_NAME)

        if raw_token is not None:
            try:
                validated_token = self.get_validated_token(raw_token)
                user = self.get_user(validated_token)
                apply_active_workspace(request, user, validated_token)
                return user, validated_token
            except PermissionDenied:
                raise
            except Exception:
                # Token in cookie is invalid/expired — fall through to header
                pass

        # Fall back to Authorization: Bearer <token> header
        auth_result = super().authenticate(request)
        if auth_result is not None:
            user, validated_token = auth_result
            apply_active_workspace(request, user, validated_token)
        return auth_result
