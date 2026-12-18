from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models

from companies.models import Company


class User(AbstractUser):
    class Role(models.TextChoices):
        OWNER = "owner", "Owner"
        ADMIN = "admin", "Primary Admin"
        MANAGER = "manager", "Secondary Admin"
        STAFF = "staff", "Staff"
        CUSTOMER = "customer", "Customer"

    company = models.ForeignKey(
        Company,
        on_delete=models.CASCADE,
        related_name="users",
        null=True,
        blank=True,
        help_text="Company workspace this user belongs to.",
    )
    role = models.CharField(
        max_length=50,
        default="employee",
        db_index=True,
    )
    avatar = models.URLField(
        max_length=512,
        null=True,
        blank=True,
        help_text="URL to the user's avatar image.",
    )
    timezone = models.CharField(
        max_length=50,
        default="UTC",
        help_text="User's preferred timezone.",
    )
    designation = models.CharField(max_length=100, blank=True, null=True, help_text="User's job title or designation.")
    department = models.CharField(max_length=100, blank=True, null=True, help_text="Department the user belongs to.")
    employee_id = models.CharField(max_length=100, blank=True, null=True, help_text="Employee ID or code.")
    prefix = models.CharField(max_length=10, blank=True, null=True)
    mobile = models.CharField(max_length=20, blank=True, null=True)
    email_verified = models.BooleanField(default=True, help_text="False only for self-serve sign-ups awaiting email confirmation")
    country = models.CharField(max_length=100, blank=True, null=True)
    language = models.CharField(max_length=50, blank=True, null=True)
    gender = models.CharField(max_length=20, blank=True, null=True)
    receive_email_notifications = models.BooleanField(default=True)
    enable_google_calendar = models.BooleanField(default=False)
    notify_new_lead = models.BooleanField(default=True)
    notify_deal_stage = models.BooleanField(default=True)
    notify_task_deadline = models.BooleanField(default=True)
    notify_workspace_updates = models.BooleanField(default=True)
    email_notifications = models.JSONField(default=dict, blank=True)
    slack_notifications = models.JSONField(default=dict, blank=True)
    push_notifications = models.JSONField(default=dict, blank=True)
    can_manage_team = models.BooleanField(
        default=False,
        help_text="Grant team management access to this staff member."
    )
    emergency_contacts = models.JSONField(default=list, blank=True)
    two_factor_enabled = models.BooleanField(
        default=False,
        help_text="Designates whether this user has two-factor authentication enabled."
    )
    two_factor_method = models.CharField(
        max_length=30,
        default="disabled",
        choices=[
            ("disabled", "Disabled"),
            ("email", "Email Code"),
            ("google_authenticator", "Google Authenticator"),
        ],
        help_text="The preferred method for two-factor authentication."
    )
    two_factor_secret = models.CharField(
        max_length=64,
        blank=True,
        null=True,
        help_text="The base32 secret key used for two-factor authentication."
    )
    two_factor_email_code = models.CharField(
        max_length=10,
        blank=True,
        null=True,
        help_text="The temporary code sent via email for two-factor verification."
    )
    two_factor_email_code_created = models.DateTimeField(
        blank=True,
        null=True,
        help_text="The timestamp when the temporary email code was generated."
    )

    class Meta:
        ordering = ("username",)

    def __str__(self):
        return self.get_full_name() or self.username

    @property
    def is_company_owner(self):
        return self.role == self.Role.OWNER

    @property
    def has_management_access(self):
        if not self.role:
            return bool(self.can_manage_team or self.is_staff or self.is_superuser)
        role_lower = str(self.role).lower().strip()
        return (
            role_lower in [self.Role.OWNER, self.Role.ADMIN, self.Role.MANAGER, "secondary_admin", "lead", "team_lead"]
            or "manager" in role_lower
            or "admin" in role_lower
            or bool(self.can_manage_team or self.is_staff or self.is_superuser)
        )

    def activate_workspace(self, company, role=None):
        """Temporarily bind this user instance to another accessible workspace for the request."""
        if company is None:
            return
        if not getattr(self, "_workspace_overridden", False):
            self._home_company_id = self.company_id
            self._home_role = self.role
        self._workspace_overridden = True
        self.company = company
        if role:
            self.role = role

    def get_home_company_id(self):
        if getattr(self, "_workspace_overridden", False):
            return self._home_company_id
        return self.company_id

    def get_home_role(self):
        if getattr(self, "_workspace_overridden", False):
            return self._home_role
        return self.role

    def get_accessible_workspaces(self):
        """Return deduplicated workspaces accessible to this user, primary first."""
        home_company_id = self.get_home_company_id()
        home_role = self.get_home_role()
        items = {}

        if self.pk:
            memberships = (
                self.workspace_memberships.filter(is_active=True)
                .select_related("company")
                .order_by("company__name")
            )
            for membership in memberships:
                if membership.company_id:
                    items[membership.company_id] = {
                        "company": membership.company,
                        "role": membership.role or home_role,
                        "is_primary": membership.company_id == home_company_id,
                    }

        if home_company_id is not None:
            if home_company_id not in items:
                home_company = (
                    self.company
                    if self.company_id == home_company_id
                    else Company.objects.filter(pk=home_company_id).first()
                )
                if home_company is not None:
                    items[home_company_id] = {
                        "company": home_company,
                        "role": home_role,
                        "is_primary": True,
                    }
            else:
                items[home_company_id]["is_primary"] = True

        return sorted(
            items.values(),
            key=lambda entry: (not entry["is_primary"], (entry["company"].name or "").lower()),
        )

    def resolve_workspace(self, company_id):
        """Return (Company, role) if user can access company_id, else None."""
        import uuid

        if not company_id or not self.pk:
            return None
        try:
            target_uuid = uuid.UUID(str(company_id))
        except (ValueError, TypeError):
            return None

        home_company_id = self.get_home_company_id()
        home_role = self.get_home_role()

        membership = (
            self.workspace_memberships.filter(company_id=target_uuid, is_active=True)
            .select_related("company")
            .first()
        )
        if membership:
            return membership.company, (membership.role or home_role)

        if home_company_id is not None and home_company_id == target_uuid:
            home_company = (
                self.company
                if self.company_id == home_company_id
                else Company.objects.filter(pk=home_company_id).first()
            )
            if home_company is not None:
                return home_company, home_role

        return None

    def has_company_access(self, company_id):
        if not company_id:
            return False
        if self.get_home_company_id() == company_id:
            return True
        if not self.pk:
            return False
        return self.workspace_memberships.filter(company_id=company_id, is_active=True).exists()

    def clean(self):
        super().clean()
        if not self.is_superuser and self.company_id is None:
            raise ValidationError(
                {"company": "A company is required for non-superuser accounts."}
            )

    def save(self, *args, **kwargs):
        if not self.two_factor_secret:
            import base64
            import secrets
            random_bytes = secrets.token_bytes(10)
            secret = base64.b32encode(random_bytes).decode("utf-8")
            self.two_factor_secret = secret.rstrip("=")
        if getattr(self, "_workspace_overridden", False):
            # Never persist temporary per-request workspace overrides onto the User row.
            active_company = self.company
            active_role = self.role
            self.company_id = self._home_company_id
            self._state.fields_cache.pop("company", None)
            self.role = self._home_role
            try:
                self.full_clean()
                super().save(*args, **kwargs)
            finally:
                self.company = active_company
                self.role = active_role
            return
        self.full_clean()
        super().save(*args, **kwargs)


class WorkspaceMembership(models.Model):
    """Grants a single User account access to additional Company workspaces."""

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="workspace_memberships",
    )
    company = models.ForeignKey(
        Company,
        on_delete=models.CASCADE,
        related_name="workspace_memberships",
    )
    role = models.CharField(
        max_length=50,
        default=User.Role.OWNER,
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("company__name",)
        unique_together = ("user", "company")

    def __str__(self):
        return f"{self.user.email} -> {self.company.name} ({self.role})"


class TeamInvitation(models.Model):
    import uuid
    from datetime import timedelta
    from django.utils import timezone

    company = models.ForeignKey(
        Company,
        on_delete=models.CASCADE,
        related_name="invitations",
    )
    email = models.EmailField(db_index=True)
    first_name = models.CharField(max_length=150, blank=True, null=True)
    last_name = models.CharField(max_length=150, blank=True, null=True)
    designation = models.CharField(max_length=100, blank=True, null=True)
    department = models.CharField(max_length=100, blank=True, null=True)
    employee_id = models.CharField(max_length=100, blank=True, null=True)
    personal_message = models.TextField(blank=True, null=True)
    role = models.CharField(
        max_length=50,
        default="employee",
    )
    token = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    invited_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name="sent_invitations",
    )
    is_accepted = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()

    class Meta:
        ordering = ("-created_at",)
        unique_together = ("company", "email")

    def __str__(self):
        return f"{self.email} -> {self.company.name} ({self.role})"

    def save(self, *args, **kwargs):
        if not self.expires_at:
            from datetime import timedelta
            from django.utils import timezone
            self.expires_at = timezone.now() + timedelta(days=7)
        super().save(*args, **kwargs)

    @property
    def is_expired(self):
        from django.utils import timezone
        return timezone.now() > self.expires_at
