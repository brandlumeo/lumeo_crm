import logging
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import models, transaction
from django.utils import timezone
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from rest_framework import status
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.exceptions import TokenError

from .cookie_auth import COOKIE_ACCESS_TOKEN_NAME
from companies.models import PlatformSettings
from .models import User, TeamInvitation, WorkspaceMembership
from .serializers import UserSerializer, TeamInvitationSerializer

logger = logging.getLogger(__name__)

class MyRefreshToken(RefreshToken):
    @classmethod
    def for_user(cls, user, record_login=True, active_company_id=None):
        token = super().for_user(user)
        if record_login:
            # JWT logins don't go through Django's login(), so last_login was never set.
            User.objects.filter(pk=user.pk).update(last_login=timezone.now())
        token['first_name'] = user.first_name
        token['last_name'] = user.last_name
        token['username'] = user.username
        if active_company_id:
            token['active_company_id'] = str(active_company_id)
        return token

VERIFY_SALT = "lumeo.email-verify"
VERIFY_MAX_AGE = 3 * 24 * 3600


def needs_email_verification(user):
    if user.is_superuser or getattr(user, "email_verified", True):
        return False
    from companies.models import PlatformSettings
    return PlatformSettings.get_settings().require_email_verification


def send_verification_email(user):
    from django.core import signing
    from accounts.emails import build_premium_email

    token = signing.dumps({"u": user.pk, "e": user.email}, salt=VERIFY_SALT)
    frontend = getattr(settings, "FRONTEND_URL", "http://localhost:3000").rstrip("/")
    link = f"{frontend}/verify-email?token={token}"
    name = user.first_name or user.username
    try:
        build_premium_email(
            subject="Confirm your email for Lumeo CRM",
            heading="Confirm your email",
            body_text=f"Hi {name},\n\nConfirm your email address to activate your Lumeo workspace:\n{link}\n\nThis link expires in 3 days.",
            body_html=f"<p>Hi <strong>{name}</strong>,</p><p>Confirm your email address to activate your Lumeo workspace. This link expires in 3 days.</p>",
            pre_header="WELCOME",
            action_url=link,
            action_text="Confirm email",
            to_email=user.email,
        ).send(fail_silently=False)
    except Exception as exc:
        logger.error("Failed to send verification email to %s: %s", user.email, exc)


def registration_message():
    """Same text for new and already-registered emails, so sign-up can't be used to find accounts."""
    if PlatformSettings.get_settings().require_email_verification:
        return "Almost there! If this email is new, we've sent a confirmation link. Click it to activate your workspace, then sign in."
    return "Registration received. If this email is new, your workspace is being created. Please check your inbox or proceed to login."


class VerifyEmailView(APIView):
    """POST {token} -> marks the email verified and signs the user in."""

    permission_classes = [AllowAny]
    throttle_scope = "login"

    def post(self, request):
        from django.core import signing

        try:
            data = signing.loads(request.data.get("token", ""), salt=VERIFY_SALT, max_age=VERIFY_MAX_AGE)
        except signing.SignatureExpired:
            return Response({"detail": "This link has expired. Request a new one from the login page.", "code": "expired"}, status=status.HTTP_400_BAD_REQUEST)
        except signing.BadSignature:
            return Response({"detail": "This link is invalid.", "code": "invalid"}, status=status.HTTP_400_BAD_REQUEST)
        user = User.objects.filter(pk=data.get("u"), email=data.get("e"), is_active=True).first()
        if user is None:
            return Response({"detail": "This link is invalid.", "code": "invalid"}, status=status.HTTP_400_BAD_REQUEST)
        if not user.email_verified:
            User.objects.filter(pk=user.pk).update(email_verified=True)
        refresh = MyRefreshToken.for_user(user)
        response = Response({"access": str(refresh.access_token), "refresh": str(refresh), "verified": True})
        _set_auth_cookies(response, refresh)
        return response


class ResendVerificationView(APIView):
    """POST {email}. Always answers the same way, so it can't be used to probe for accounts."""

    permission_classes = [AllowAny]
    throttle_scope = "login"

    def post(self, request):
        email = (request.data.get("email") or "").strip().lower()
        user = User.objects.filter(email__iexact=email, is_active=True, email_verified=False).first() if email else None
        if user is not None:
            send_verification_email(user)
        return Response({"detail": "If that address is waiting for confirmation, a new link is on its way."})


class PlatformFlagsView(APIView):
    """Public, non-sensitive platform switches the frontend needs."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        from companies.models import PlatformSettings
        ps = PlatformSettings.get_settings()
        return Response({
            "ai_enabled": ps.enable_ai_features,
            "signups_open": ps.allow_new_registrations,
            "email_verification": ps.require_email_verification,
        })


# ── Cookie helpers ────────────────────────────────────────────────────────────

COOKIE_REFRESH_TOKEN_NAME = "lumeo_refresh"

def _cookie_kwargs(max_age: int, is_production: bool) -> dict:
    """Returns cookie attributes that are Secure in production."""
    return {
        "httponly": True,
        "samesite": "None" if is_production else "Lax",
        "path": "/",
        "max_age": max_age,
        # Secure=True requires HTTPS — only set in production
        "secure": is_production,
    }


COOKIE_SESSION_NAME = "lumeo_session"  # non-HttpOnly, for Next.js middleware check

def _set_auth_cookies(response: Response, refresh: RefreshToken) -> None:
    """
    Hybrid auth pattern:
      - lumeo_refresh : HttpOnly cookie  → refresh token, never readable by JS
      - lumeo_session : plain cookie     → session indicator for Next.js middleware
    The ACCESS token is returned in the response body and stored in sessionStorage.
    """
    is_prod = not settings.DEBUG
    refresh_lifetime = settings.SIMPLE_JWT.get(
        "REFRESH_TOKEN_LIFETIME", timedelta(days=7)
    )
    max_age = int(refresh_lifetime.total_seconds())

    # Refresh token — HttpOnly, never readable by JS
    response.set_cookie(
        COOKIE_REFRESH_TOKEN_NAME,
        str(refresh),
        **_cookie_kwargs(max_age, is_prod),
    )
    # Session indicator — NOT HttpOnly so Next.js middleware can read it
    response.set_cookie(
        COOKIE_SESSION_NAME,
        "1",
        httponly=False,
        samesite="None" if is_prod else "Lax",
        path="/",
        max_age=max_age,
        secure=is_prod,
    )


def _clear_auth_cookies(response: Response) -> None:
    """Deletes the refresh and session cookies."""
    response.delete_cookie(COOKIE_REFRESH_TOKEN_NAME, path="/")
    response.delete_cookie(COOKIE_SESSION_NAME, path="/")

# ── Auth views ───────────────────────────────────────────────────────────────

class CookieTokenObtainView(APIView):
    """
    POST /api/v1/accounts/token/
    Authenticates the user and:
      - Returns {"access": "<token>"} in the response body or 2FA required response.
      - Sets lumeo_refresh as an HttpOnly cookie (refresh token)
      - Sets lumeo_session as a plain cookie (middleware auth indicator)
    """
    permission_classes = [AllowAny]
    throttle_scope = "login"  # ties in with AXES / DRF throttling

    def post(self, request):
        username = request.data.get("username", "").strip()
        password = request.data.get("password", "")

        if not username or not password:
            return Response(
                {"detail": "Username and password are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        from axes.helpers import get_credentials
        from axes.handlers.proxy import AxesProxyHandler
        
        credentials = get_credentials(username=username, request=request)
        if AxesProxyHandler.is_locked(request, credentials=credentials):
            return Response(
                {"detail": "This account is temporarily locked due to multiple failed login attempts. Please try again later."},
                status=status.HTTP_403_FORBIDDEN,
            )

        user = authenticate(request, username=username, password=password)
        if user is None:
            logger.info("Failed login attempt for %r", username)
            return Response(
                {"detail": "No active account found with the given credentials."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        if not user.is_active:
            return Response(
                {"detail": "This account has been disabled."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        if needs_email_verification(user):
            return Response(
                {"detail": "Please confirm your email address first. We've sent you a link.", "code": "email_unverified"},
                status=status.HTTP_403_FORBIDDEN,
            )

        # Check if Two-Factor Authentication is enabled
        if user.two_factor_enabled:
            if user.two_factor_method == "email":
                import random
                code = str(random.randint(100000, 999999))
                user.two_factor_email_code = code
                user.two_factor_email_code_created = timezone.now()
                user.save(update_fields=["two_factor_email_code", "two_factor_email_code_created"])
                
                # Try sending a real email
                try:
                    from accounts.emails import build_premium_email
                    html_msg = f"""
                        <p>Hi <strong>{user.first_name or user.username}</strong>,</p>
                        <p>Your security verification code is:</p>
                        <div style="background-color: #f3f4f6; padding: 16px; border-radius: 8px; font-size: 32px; font-weight: bold; letter-spacing: 4px; text-align: center; color: #1A1714; margin: 24px 0;">
                            {code}
                        </div>
                        <p>This code will expire in 5 minutes.</p>
                    """
                    msg = build_premium_email(
                        subject="Lumeo CRM - Your Security Verification Code",
                        heading="Verification Code",
                        body_text=f"Hi {user.first_name or user.username},\n\nYour security verification code is: {code}\nThis code will expire in 5 minutes.",
                        body_html=html_msg,
                        pre_header="SECURITY",
                        to_email=user.email
                    )
                    msg.send(fail_silently=False)
                except Exception as exc:
                    logger.error("Failed to send 2FA email to %s: %s", user.email, exc)
                
                email_parts = user.email.split("@")
                masked_email = email_parts[0][0] + "***" + email_parts[0][-1] + "@" + email_parts[1] if len(email_parts[0]) > 2 else user.email
                
                return Response({
                    "two_factor_required": True,
                    "two_factor_method": "email",
                    "email_masked": masked_email,
                })
                
            elif user.two_factor_method == "google_authenticator":
                return Response({
                    "two_factor_required": True,
                    "two_factor_method": "google_authenticator",
                })

        refresh = MyRefreshToken.for_user(user)
        # Return both tokens in body to avoid third-party cookie blocking on decoupled domains
        response = Response({
            "access": str(refresh.access_token),
            "refresh": str(refresh)
        })
        _set_auth_cookies(response, refresh)
        return response


class Verify2FAView(APIView):
    """
    POST /api/v1/accounts/token/verify-2fa/
    Verifies 2FA code and issues JWT tokens on success.
    """
    permission_classes = [AllowAny]
    throttle_scope = "login"

    def post(self, request):
        username = request.data.get("username", "").strip()
        password = request.data.get("password", "")
        code = request.data.get("two_factor_code", "").strip()

        if not username or not password or not code:
            return Response(
                {"detail": "Username, password, and code are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        user = authenticate(request, username=username, password=password)
        if user is None or not user.is_active:
            return Response(
                {"detail": "Invalid credentials."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        if not user.two_factor_enabled:
            return Response(
                {"detail": "2FA is not enabled for this account."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if user.two_factor_method == "google_authenticator":
            from .serializers import verify_totp
            if not verify_totp(user.two_factor_secret, code):
                return Response(
                    {"detail": "Invalid verification code. Please check your authenticator app and try again."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        elif user.two_factor_method == "email":
            if not user.two_factor_email_code or user.two_factor_email_code != code:
                return Response(
                    {"detail": "Invalid verification code."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if timezone.now() > user.two_factor_email_code_created + timedelta(minutes=5):
                return Response(
                    {"detail": "Verification code has expired."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            user.two_factor_email_code = None
            user.two_factor_email_code_created = None
            user.save(update_fields=["two_factor_email_code", "two_factor_email_code_created"])
        else:
            return Response(
                {"detail": "Invalid 2FA method."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Success: login user and issue token
        refresh = MyRefreshToken.for_user(user)
        response = Response({
            "access": str(refresh.access_token),
            "refresh": str(refresh)
        })
        _set_auth_cookies(response, refresh)
        return response


class CookieTokenRefreshView(APIView):
    """
    POST /api/v1/accounts/token/refresh/
    Uses the HttpOnly lumeo_refresh cookie to issue a new access token.
    Returns {"access": "<new_token>"} in the body.
    """
    permission_classes = [AllowAny]

    def post(self, request):
        # Support both cookie and body to fix third-party cookie blocking
        raw_refresh = request.data.get("refresh") or request.COOKIES.get(COOKIE_REFRESH_TOKEN_NAME)
        if not raw_refresh:
            return Response(
                {"detail": "Refresh token not found in cookies or request body."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        try:
            refresh = RefreshToken(raw_refresh)
            refresh.verify()
        except TokenError as e:
            response = Response(
                {"detail": str(e)}, status=status.HTTP_401_UNAUTHORIZED
            )
            _clear_auth_cookies(response)
            return response

        user_id = refresh.get("user_id")
        user = User.objects.filter(pk=user_id, is_active=True).first()
        if user is None:
            response = Response({"detail": "Account is no longer active."}, status=status.HTTP_401_UNAUTHORIZED)
            _clear_auth_cookies(response)
            return response

        active_company_id = refresh.get("active_company_id")
        if active_company_id and not refresh.get("imp"):
            if user.resolve_workspace(active_company_id) is None:
                refresh.payload.pop("active_company_id", None)

        if not refresh.get("imp"):
            # Sliding session: every refresh gets a fresh lifetime, so people who keep using
            # the app ("Stay signed in") are never forced to sign in again. Impersonation
            # tokens keep their fixed 2-hour expiry.
            refresh.set_jti()
            refresh.set_iat()
            refresh.set_exp()

        if user_id and not refresh.get("imp"):
            # Refreshes happen every ~30 min while someone is using the app: a good "last seen".
            stale = timezone.now() - timedelta(minutes=15)
            User.objects.filter(pk=user_id).filter(
                models.Q(last_login__isnull=True) | models.Q(last_login__lt=stale)
            ).update(last_login=timezone.now())

        # Return both tokens to keep localStorage updated
        response = Response({
            "access": str(refresh.access_token),
            "refresh": str(refresh)
        })
        if not refresh.get("imp"):
            # Never overwrite the admin's own cookie with an impersonation token.
            _set_auth_cookies(response, refresh)
        return response


class LogoutView(APIView):
    """
    POST /api/v1/accounts/logout/
    Blacklists the refresh token (if using token blacklisting) and clears cookies.
    """
    permission_classes = [AllowAny]

    def post(self, request):
        raw_refresh = request.COOKIES.get(COOKIE_REFRESH_TOKEN_NAME) or request.data.get("refresh")
        if raw_refresh:
            try:
                # Attempt to blacklist — only works if INSTALLED_APPS includes
                # 'rest_framework_simplejwt.token_blacklist'
                RefreshToken(raw_refresh).blacklist()
            except Exception:
                pass  # Blacklisting is optional; clearing the cookie is enough

        response = Response({"detail": "Logged out successfully."})
        _clear_auth_cookies(response)
        return response


class RegisterView(APIView):
    """
    POST /api/v1/accounts/register/
    Self-serve registration: creates a Company and an Owner User.
    Returns access token and sets auth cookies.
    """
    permission_classes = [AllowAny]
    throttle_scope = "login"

    def post(self, request):
        if not PlatformSettings.get_settings().allow_new_registrations:
            return Response(
                {"detail": "New sign-ups are currently closed. Please contact support."},
                status=status.HTTP_403_FORBIDDEN,
            )
        email = request.data.get("email", "").strip().lower()
        password = request.data.get("password", "")
        first_name = request.data.get("first_name", "").strip()
        last_name = request.data.get("last_name", "").strip()
        company_name = request.data.get("company_name", "").strip()

        if not all([email, password, first_name, last_name, company_name]):
            return Response(
                {"detail": "All fields are required (email, password, first_name, last_name, company_name)."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if User.objects.filter(email=email).exists() or User.objects.filter(username=email).exists():
            # Anti-enumeration: queue an email instead of returning a 400
            from notifications.tasks import send_notification_email
            frontend_url = getattr(settings, 'FRONTEND_URL', 'http://localhost:3000')
            send_notification_email.delay(
                to_email=email,
                title="Login Attempt / Account Exists",
                body=f"Someone (hopefully you) tried to register a Lumeo CRM account with this email address, but you already have an account! You can log in here: {frontend_url}/login"
            )
            return Response(
                {"detail": registration_message()},
                status=status.HTTP_200_OK,
            )

        try:
            validate_password(password)
        except DjangoValidationError as e:
            return Response({"detail": " ".join(e.messages)}, status=status.HTTP_400_BAD_REQUEST)

        try:
            with transaction.atomic():
                from companies.models import Company
                company = Company.objects.create(
                    name=company_name,
                    status=Company.Status.TRIAL,
                    trial_ends_at=timezone.now() + timedelta(days=14),
                )

                user = User.objects.create_user(
                    username=email,
                    email=email,
                    password=password,
                    first_name=first_name,
                    last_name=last_name,
                    company=company,
                    role=User.Role.ADMIN,
                )
        except DjangoValidationError as e:
            return Response({"detail": " ".join(e.messages) if hasattr(e, 'messages') else str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"detail": f"Registration failed: {str(e)}"}, status=status.HTTP_400_BAD_REQUEST)

        if PlatformSettings.get_settings().require_email_verification:
            User.objects.filter(pk=user.pk).update(email_verified=False)
            user.email_verified = False
            send_verification_email(user)

        # Create welcome notification outside transaction.atomic so email/Celery errors don't rollback user creation
        from notifications.models import Notification
        from notifications.tasks import send_notification_email
        from django.conf import settings
        try:
            Notification.objects.create(
                user=user,
                notification_type=Notification.Type.GENERAL,
                title="Welcome to Lumeo CRM!",
                body=f"Hi {first_name}, welcome to Lumeo! Your workspace '{company_name}' is ready. Get started by inviting your team."
            )
            admin_email = getattr(settings, 'ADMIN_NOTIFICATION_EMAIL', 'brandlumeollp@gmail.com')
            send_notification_email.delay(
                to_email=admin_email,
                title=f"🚀 New User Registration: {first_name} {last_name} ({company_name})",
                body=f"A new user has registered on Lumeo CRM!\n\nName: {first_name} {last_name}\nEmail: {email}\nCompany: {company_name}"
            )
        except Exception:
            pass

        # Remove token and auth cookies to prevent enumeration via success vs failure paths
        return Response(
            {"detail": registration_message()},
            status=status.HTTP_200_OK
        )


# ── Profile / user views ──────────────────────────────────────────────────────


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        serializer = UserSerializer(request.user)
        return Response(serializer.data)

    def put(self, request):
        serializer = UserSerializer(request.user, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class SwitchWorkspaceView(APIView):
    """POST /api/v1/accounts/switch-workspace/ {company_id} -> re-scope JWT to another accessible workspace."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        if request.auth and request.auth.get("imp"):
            return Response(
                {"detail": "Workspace switching is disabled during admin impersonation."},
                status=status.HTTP_403_FORBIDDEN,
            )
        company_id = request.data.get("company_id")
        if not company_id:
            return Response(
                {"detail": "company_id is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        resolved = request.user.resolve_workspace(company_id)
        if resolved is None:
            return Response(
                {"detail": "You do not have access to this workspace."},
                status=status.HTTP_403_FORBIDDEN,
            )
        company, role = resolved
        request.user.activate_workspace(company, role)
        refresh = MyRefreshToken.for_user(
            request.user,
            record_login=False,
            active_company_id=str(company.id),
        )
        response = Response({
            "access": str(refresh.access_token),
            "refresh": str(refresh),
            "user": UserSerializer(request.user).data,
        })
        _set_auth_cookies(response, refresh)
        return response

class PasswordUpdateView(APIView):
    permission_classes = [IsAuthenticated]

    def put(self, request):
        from .serializers import PasswordUpdateSerializer
        serializer = PasswordUpdateSerializer(data=request.data)
        if serializer.is_valid():
            if not request.user.check_password(serializer.validated_data["current_password"]):
                return Response({"current_password": ["Wrong password."]}, status=status.HTTP_400_BAD_REQUEST)
            request.user.set_password(serializer.validated_data["new_password"])
            request.user.save()
            
            from notifications.tasks import send_notification_email
            send_notification_email.delay(
                to_email=request.user.email,
                title="Security Alert: Password Changed",
                body=f"Hi {request.user.first_name or request.user.username},\n\nYour account password was just changed. If you did not make this change, please contact support immediately."
            )
            
            return Response({"detail": "Password updated successfully."})
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class TeamListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        primary_users = list(
            User.objects.filter(company=request.user.company).exclude(role=User.Role.CUSTOMER)
        )
        primary_ids = {u.id for u in primary_users}
        linked_memberships = (
            WorkspaceMembership.objects.filter(company=request.user.company, is_active=True)
            .exclude(user_id__in=primary_ids)
            .exclude(user__role=User.Role.CUSTOMER)
            .select_related("user")
        )
        linked_users = []
        for membership in linked_memberships:
            member = membership.user
            member.activate_workspace(request.user.company, membership.role)
            linked_users.append(member)

        all_users = primary_users + linked_users
        invites = TeamInvitation.objects.filter(
            company=request.user.company,
            is_accepted=False
        )
        return Response({
            "users": UserSerializer(all_users, many=True).data,
            "invites": TeamInvitationSerializer(invites, many=True).data,
        })


class TeamMemberUpdateView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, pk):
        if not request.user.has_management_access:
            return Response({"detail": "Only admins and managers can manage team roles."}, status=status.HTTP_403_FORBIDDEN)
        
        try:
            member = User.objects.get(pk=pk, company=request.user.company)
        except User.DoesNotExist:
            return Response({"detail": "User not found."}, status=status.HTTP_404_NOT_FOUND)

        if "can_manage_team" in request.data:
            member.can_manage_team = request.data["can_manage_team"]

        if "role" in request.data:
            member.role = request.data["role"]

        if "first_name" in request.data:
            member.first_name = request.data["first_name"]
            
        if "last_name" in request.data:
            member.last_name = request.data["last_name"]
            
        if "designation" in request.data:
            member.designation = request.data["designation"]
            
        if "department" in request.data:
            member.department = request.data["department"]
            
        if "employee_id" in request.data:
            member.employee_id = request.data["employee_id"]

        member.save()

        return Response(UserSerializer(member).data)

    def delete(self, request, pk):
        if not request.user.has_management_access:
            return Response({"detail": "Only admins and managers can manage team roles."}, status=status.HTTP_403_FORBIDDEN)
        
        try:
            member = User.objects.get(pk=pk, company=request.user.company)
        except User.DoesNotExist:
            return Response({"detail": "User not found."}, status=status.HTTP_404_NOT_FOUND)

        if member == request.user:
            return Response({"detail": "You cannot remove yourself."}, status=status.HTTP_400_BAD_REQUEST)
            
        if member.role == User.Role.OWNER and request.user.role != User.Role.OWNER:
            return Response({"detail": "You cannot remove the owner."}, status=status.HTTP_403_FORBIDDEN)
            
        member.delete()
        return Response({"detail": "Team member removed."}, status=status.HTTP_204_NO_CONTENT)


class TeamMemberResetPasswordView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        if not request.user.has_management_access:
            return Response({"detail": "Only admins and managers can manage team passwords."}, status=status.HTTP_403_FORBIDDEN)

        try:
            member = User.objects.get(pk=pk, company=request.user.company)
        except User.DoesNotExist:
            return Response({"detail": "User not found."}, status=status.HTTP_404_NOT_FOUND)

        if member.role == User.Role.OWNER and request.user.role != User.Role.OWNER:
            return Response({"detail": "You cannot reset the owner's password."}, status=status.HTTP_403_FORBIDDEN)

        # Generate a standard temporary password
        new_password = f"LumeoCRM@{member.id}2026"
        member.set_password(new_password)
        member.save()

        return Response({
            "detail": "Password has been successfully reset.",
            "temporary_password": new_password
        })


class InviteMemberView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        # Owners, Admins, Managers, and users with has_management_access can invite
        if not request.user.has_management_access:
            return Response({"error": "Permission denied"}, status=status.HTTP_403_FORBIDDEN)

        email = request.data.get("email")
        role = request.data.get("role", "employee")
        first_name = request.data.get("first_name", "")
        last_name = request.data.get("last_name", "")
        designation = request.data.get("designation", "")
        department = request.data.get("department", "")
        personal_message = request.data.get("personal_message", "")

        # Managers cannot invite admins or other managers
        if request.user.role not in [User.Role.OWNER, User.Role.ADMIN]:
            company_roles = request.user.company.roles if request.user.company else []
            invited_role_data = next((r for r in company_roles if r.get("id") == role), None)
            
            if role in ["admin", "owner", "manager"] or (invited_role_data and invited_role_data.get("isAdmin")):
                return Response({"error": "Managers cannot invite administrators or other managers"}, status=status.HTTP_403_FORBIDDEN)

        if not email:
            return Response({"error": "Email is required"}, status=status.HTTP_400_BAD_REQUEST)

        # Check if user already exists
        if User.objects.filter(email=email).exists():
            return Response({"error": "User with this email already exists"}, status=status.HTTP_400_BAD_REQUEST)

        # If an unaccepted invite already exists (e.g. from an earlier failed email or localhost), delete it so we can create a fresh invite and send a new email
        TeamInvitation.objects.filter(
            company=request.user.company,
            email=email,
            is_accepted=False,
        ).delete()

        if request.user.company:
            try:
                subscription = request.user.company.subscription
                limits = subscription.plan_limits
                max_users = limits.get("max_users", 0)
                current_users = User.objects.filter(company=request.user.company, is_active=True).count()
                current_invites = TeamInvitation.objects.filter(company=request.user.company, is_accepted=False).count()
                if (current_users + current_invites) >= max_users:
                    return Response(
                        {"error": f"Team member limit reached. Your plan allows up to {max_users} users."},
                        status=status.HTTP_403_FORBIDDEN
                    )
            except Exception:
                pass

        invite = TeamInvitation.objects.create(
            company=request.user.company,
            email=email,
            first_name=first_name,
            last_name=last_name,
            designation=designation,
            department=department,
            personal_message=personal_message,
            role=role,
            invited_by=request.user
        )

        frontend_url = getattr(settings, "FRONTEND_URL", "http://localhost:3000")
        invite_url = f"{frontend_url}/accept-invite?token={invite.token}"

        # Send invite email via Celery task (non-blocking)
        from .tasks import send_invite_email
        inviter_name = request.user.get_full_name() or request.user.username
        company_name = request.user.company.name if request.user.company else "Lumeo CRM"
        recipient_name = f"{first_name} {last_name}".strip()
        try:
            send_invite_email.delay(email, inviter_name, company_name, invite_url, recipient_name, designation, department, personal_message)
        except Exception:
            pass

        return Response(TeamInvitationSerializer(invite).data, status=status.HTTP_201_CREATED)


class AcceptInviteView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        token = request.query_params.get("token")
        if not token:
            return Response({"error": "Token is required"}, status=status.HTTP_400_BAD_REQUEST)
        try:
            invite = TeamInvitation.objects.get(token=token, is_accepted=False)
        except TeamInvitation.DoesNotExist:
            return Response({"error": "Invalid or expired invite token"}, status=status.HTTP_404_NOT_FOUND)

        if invite.is_expired:
            return Response({"error": "Invite has expired"}, status=status.HTTP_400_BAD_REQUEST)

        return Response({
            "email": invite.email,
            "first_name": invite.first_name or "",
            "last_name": invite.last_name or "",
            "designation": invite.designation or "",
            "department": invite.department or "",
            "company_name": invite.company.name if invite.company else "",
            "role": invite.role,
        })

    def post(self, request):
        token = request.data.get("token")
        password = request.data.get("password")
        first_name = request.data.get("first_name", "")
        last_name = request.data.get("last_name", "")

        if not all([token, password, first_name, last_name]):
            return Response({"error": "Missing fields"}, status=status.HTTP_400_BAD_REQUEST)

        try:
            invite = TeamInvitation.objects.get(token=token, is_accepted=False)
        except TeamInvitation.DoesNotExist:
            return Response({"error": "Invalid or expired invite token"}, status=status.HTTP_400_BAD_REQUEST)

        if invite.is_expired:
            return Response({"error": "Invite has expired"}, status=status.HTTP_400_BAD_REQUEST)

        # H9 fix: validate password strength using Django's AUTH_PASSWORD_VALIDATORS
        try:
            validate_password(password)
        except DjangoValidationError as e:
            return Response({"password": list(e.messages)}, status=status.HTTP_400_BAD_REQUEST)

        try:
            with transaction.atomic():
                # Check if user already exists
                user = User.objects.filter(email=invite.email).first()
                
                if user:
                    # User already exists, just update them with company/role if needed
                    user.company = invite.company
                    user.role = invite.role
                    user.designation = invite.designation
                    user.department = invite.department
                    user.first_name = first_name
                    user.last_name = last_name
                    # Only set password if they don't have one (e.g. they only signed in with Google before)
                    # Or just override it since they provided it during invite acceptance
                    user.set_password(password)
                    user.save()
                else:
                    # Create new user
                    user = User.objects.create_user(
                        username=invite.email,
                        email=invite.email,
                        password=password,
                        first_name=first_name,
                        last_name=last_name,
                        designation=invite.designation,
                        department=invite.department,
                        company=invite.company,
                        role=invite.role,
                    )
                
                invite.is_accepted = True
                invite.save()

            # Generate JWT tokens for immediate login
            refresh = MyRefreshToken.for_user(user)

            return Response({
                "refresh": str(refresh),
                "access": str(refresh.access_token),
            }, status=status.HTTP_201_CREATED)
        except Exception as e:
            logger.error(f"Error accepting invite: {str(e)}")
            return Response({"error": "An error occurred while creating the account. Please contact support."}, status=status.HTTP_400_BAD_REQUEST)


class PasswordResetRequestView(APIView):
    """
    POST /accounts/password-reset/
    Body: { "email": "user@example.com" }

    Sends a password reset link to the user's email.
    Always returns 200 to avoid leaking whether an email is registered.
    """
    permission_classes = [AllowAny]
    throttle_scope = "password_reset"

    def post(self, request):
        email = request.data.get("email", "").strip().lower()
        if not email:
            return Response({"error": "Email is required."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            user = User.objects.get(email__iexact=email)
        except User.DoesNotExist:
            # Always return success — never reveal whether an email exists
            return Response({"detail": "If this email is registered, a reset link has been sent."})

        token = default_token_generator.make_token(user)
        uid = urlsafe_base64_encode(force_bytes(user.pk))

        frontend_url = getattr(settings, "FRONTEND_URL", "http://localhost:3000")
        reset_url = f"{frontend_url}/reset-password?uid={uid}&token={token}"

        from .tasks import send_password_reset_email
        name = user.get_full_name() or user.username
        send_password_reset_email.delay(user.email, name, reset_url)
        logger.info(f"Password reset email queued for {email}")

        return Response({"detail": "If this email is registered, a reset link has been sent."})


class PasswordResetConfirmView(APIView):
    """
    POST /accounts/password-reset/confirm/
    Body: { "uid": "...", "token": "...", "password": "new_password" }
    """
    permission_classes = [AllowAny]
    throttle_scope = "password_reset"

    def post(self, request):
        uid = request.data.get("uid", "")
        token = request.data.get("token", "")
        password = request.data.get("password", "")

        if not all([uid, token, password]):
            return Response({"error": "uid, token and password are required."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            user_pk = force_str(urlsafe_base64_decode(uid))
            user = User.objects.get(pk=user_pk)
        except (TypeError, ValueError, OverflowError, User.DoesNotExist):
            return Response({"error": "Invalid reset link."}, status=status.HTTP_400_BAD_REQUEST)

        if not default_token_generator.check_token(user, token):
            return Response({"error": "This reset link has expired or already been used."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            validate_password(password, user)
        except DjangoValidationError as exc:
            return Response({"password": list(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)

        user.set_password(password)
        user.save()
        logger.info(f"Password reset successful for user {user.email}")

        return Response({"detail": "Password reset successfully. You can now sign in."})


class ContactSupportView(APIView):
    """
    GET  /api/v1/accounts/contact-support/ : list support tickets submitted by the user (or their company).
    POST /api/v1/accounts/contact-support/ : creates a PlatformSupportTicket and alerts platform admins.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from companies.models import PlatformSupportTicket
        from django.db.models import Q

        user = request.user
        qs = PlatformSupportTicket.objects.prefetch_related("replies__author").filter(
            Q(submitted_by=user) | (Q(company=user.company) if user.company_id else Q(pk__isnull=True))
        ).order_by("-created_at")[:50]

        results = []
        for t in qs:
            results.append({
                "id": t.id,
                "subject": t.subject,
                "message": t.message,
                "status": t.status,
                "priority": t.priority,
                "company_name": t.company_name,
                "submitter_name": t.submitter_name,
                "submitter_email": t.submitter_email,
                "created_at": t.created_at,
                "updated_at": t.updated_at,
                "replies": [
                    {
                        "id": r.id,
                        "author_name": r.author_name or "Support",
                        "is_admin_reply": r.is_admin_reply,
                        "body": r.body,
                        "created_at": r.created_at,
                    }
                    for r in t.replies.all()
                ],
            })
        return Response({"results": results})

    def post(self, request):
        from companies.models import PlatformSettings, PlatformSupportTicket
        from django.contrib.auth import get_user_model

        subject = request.data.get("subject", "").strip()
        message = request.data.get("message", "").strip()
        priority = (request.data.get("priority") or PlatformSupportTicket.Priority.MEDIUM).strip().lower()
        valid_priorities = {c[0] for c in PlatformSupportTicket.Priority.choices}
        if priority not in valid_priorities:
            priority = PlatformSupportTicket.Priority.MEDIUM

        if not subject or not message:
            return Response(
                {"detail": "Subject and message are required."},
                status=status.HTTP_400_BAD_REQUEST
            )

        user = request.user
        company_name = user.company.name if user.company else "No Company Assigned"
        submitter_name = f"{user.first_name or ''} {user.last_name or ''}".strip() or user.username or user.email
        submitter_email = (user.email or user.username or "").strip()

        ticket = PlatformSupportTicket.objects.create(
            company=user.company,
            submitted_by=user,
            company_name=company_name,
            submitter_name=submitter_name,
            submitter_email=submitter_email,
            subject=subject[:255],
            message=message,
            priority=priority,
        )

        full_subject = f"Support Request #{ticket.id}: {subject} [{company_name}]"
        full_body = (
            f"New support request received from Lumeo CRM dashboard.\n\n"
            f"─── Client Details ───\n"
            f"• Ticket ID: #{ticket.id}\n"
            f"• Priority: {priority.title()}\n"
            f"• Name: {submitter_name}\n"
            f"• Username/Email: {user.username} / {user.email}\n"
            f"• Company Workspace: {company_name}\n\n"
            f"─── Message ───\n"
            f"{message}\n"
        )

        from notifications.models import Notification
        from notifications.tasks import send_notification_email
        from django.conf import settings

        ps = PlatformSettings.get_settings()
        admin_email = (ps.support_email or "").strip() or getattr(settings, 'ADMIN_NOTIFICATION_EMAIL', 'support@crm.estgrp.in')

        try:
            send_notification_email.delay(
                to_email=admin_email,
                title=full_subject,
                body=full_body
            )
        except Exception as exc:
            logger.exception("Contact support email dispatch failed: %s", exc)

        try:
            UserModel = get_user_model()
            for admin_user in UserModel.objects.filter(is_superuser=True, is_active=True):
                if admin_user.id == user.id:
                    continue
                Notification.objects.create(
                    user=admin_user,
                    notification_type=Notification.Type.GENERAL,
                    title=f"Support Ticket #{ticket.id}: {company_name}",
                    body=f"{submitter_name}: {subject}",
                )
        except Exception:
            pass

        return Response(
            {"detail": "Support message sent successfully.", "ticket_id": ticket.id},
            status=status.HTTP_200_OK
        )


class ContactSupportReplyView(APIView):
    """POST /api/v1/accounts/contact-support/<id>/reply/ : lets the submitter or company add a follow-up."""
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        from companies.models import PlatformSettings, PlatformSupportReply, PlatformSupportTicket
        from django.db.models import Q
        from django.shortcuts import get_object_or_404

        user = request.user
        ticket = get_object_or_404(
            PlatformSupportTicket.objects.filter(
                Q(submitted_by=user) | (Q(company=user.company) if user.company_id else Q(pk__isnull=True))
            ),
            pk=pk,
        )
        body = (request.data.get("body") or "").strip()
        if not body:
            return Response({"detail": "Reply message is required."}, status=status.HTTP_400_BAD_REQUEST)

        author_name = f"{user.first_name or ''} {user.last_name or ''}".strip() or user.username or user.email
        reply = PlatformSupportReply.objects.create(
            ticket=ticket,
            author=user,
            author_name=author_name,
            author_email=user.email or "",
            is_admin_reply=False,
            body=body,
        )
        if ticket.status in (PlatformSupportTicket.Status.RESOLVED, PlatformSupportTicket.Status.CLOSED):
            ticket.status = PlatformSupportTicket.Status.OPEN
            ticket.resolved_at = None
            ticket.save(update_fields=["status", "resolved_at", "updated_at"])

        try:
            from notifications.tasks import send_notification_email
            from django.conf import settings
            ps = PlatformSettings.get_settings()
            admin_email = (ps.support_email or "").strip() or getattr(settings, 'ADMIN_NOTIFICATION_EMAIL', 'support@crm.estgrp.in')
            send_notification_email.delay(
                to_email=admin_email,
                title=f"Reply on Support Ticket #{ticket.id}: {ticket.subject} [{ticket.company_name}]",
                body=f"{author_name} ({user.email}) replied:\n\n{body}",
            )
        except Exception:
            pass

        return Response({
            "id": reply.id,
            "author_name": reply.author_name,
            "is_admin_reply": reply.is_admin_reply,
            "body": reply.body,
            "created_at": reply.created_at,
        }, status=status.HTTP_201_CREATED)

class InviteUpdateView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, pk):
        if not request.user.has_management_access:
            return Response({"detail": "Permission denied"}, status=status.HTTP_403_FORBIDDEN)
        
        try:
            invite = TeamInvitation.objects.get(pk=pk, company=request.user.company)
        except TeamInvitation.DoesNotExist:
            return Response({"detail": "Invite not found."}, status=status.HTTP_404_NOT_FOUND)

        if "role" in request.data:
            invite.role = request.data["role"]
            
        if "first_name" in request.data:
            invite.first_name = request.data["first_name"]
            
        if "last_name" in request.data:
            invite.last_name = request.data["last_name"]
            
        if "designation" in request.data:
            invite.designation = request.data["designation"]
            
        if "department" in request.data:
            invite.department = request.data["department"]
            
        if "employee_id" in request.data:
            invite.employee_id = request.data["employee_id"]

        invite.save()

        return Response({"detail": "Invite updated successfully."})

class InviteResendView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        if not request.user.has_management_access:
            return Response({"error": "Permission denied"}, status=status.HTTP_403_FORBIDDEN)

        try:
            invite = TeamInvitation.objects.get(pk=pk, company=request.user.company)
        except TeamInvitation.DoesNotExist:
            return Response({"error": "Invite not found."}, status=status.HTTP_404_NOT_FOUND)

        if invite.is_accepted:
            return Response({"error": "Invite is already accepted."}, status=status.HTTP_400_BAD_REQUEST)

        # Renew the token and expiration
        import uuid
        from datetime import timedelta
        from django.utils import timezone
        invite.token = uuid.uuid4()
        invite.expires_at = timezone.now() + timedelta(days=7)
        invite.save()

        frontend_url = getattr(settings, "FRONTEND_URL", "http://localhost:3000")
        invite_url = f"{frontend_url}/accept-invite?token={invite.token}"

        from .tasks import send_invite_email
        inviter_name = request.user.get_full_name() or request.user.username
        company_name = request.user.company.name if request.user.company else "Lumeo CRM"
        recipient_name = f"{invite.first_name or ''} {invite.last_name or ''}".strip()
        
        try:
            send_invite_email.delay(
                invite.email, inviter_name, company_name, invite_url, 
                recipient_name, invite.designation, invite.department, invite.personal_message
            )
        except Exception:
            pass

        return Response({"detail": "Invite resent successfully."}, status=status.HTTP_200_OK)
