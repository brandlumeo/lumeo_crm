from rest_framework import serializers
from django.db import models

from .models import Company, Unit, PaymentMethod, InvoiceSettings

def _resolve_media_url(stored_url, request=None):
    """Return an absolute URL for stored media paths while keeping CDN/external URLs intact."""
    if not stored_url:
        return None
    if stored_url.startswith(("http://", "https://")):
        return stored_url
    if request is not None:
        return request.build_absolute_uri(stored_url)
    return stored_url


def _normalize_media_url(url):
    """Normalize local /media/ URLs to relative paths while preserving external URLs and data URIs."""
    if not url:
        return url
    if url.startswith("data:"):
        return url
    if url.startswith(("http://", "https://")):
        from urllib.parse import urlparse
        parsed = urlparse(url)
        if parsed.path.startswith("/media/"):
            return parsed.path
        return url
    return url


class CompanySerializer(serializers.ModelSerializer):
    is_trial_active = serializers.BooleanField(read_only=True)
    effective_letterhead_logo = serializers.SerializerMethodField()

    class Meta:
        model = Company
        fields = (
            "id",
            "name",
            "slug",
            "status",
            "trial_ends_at",
            "is_trial_active",
            "created_at",
            "currency",
            "domain",
            "company_email",
            "company_website",
            "address_line1",
            "address_line2",
            "city",
            "state",
            "postal_code",
            "country",
            "timezone",
            "date_format",
            "time_format",
            "language",
            "datatable_row_limit",
            "employee_can_export_data",
            "allow_client_signup",
            "need_admin_approval_after_client_signup",
            "stripe_public_key",
            "stripe_secret_key",
            "paypal_client_id",
            "paypal_secret",
            "razorpay_key_id",
            "razorpay_key_secret",
            "whatsapp_access_token",
            "whatsapp_phone_number_id",
            "whatsapp_business_account_id",
            "meta_pixel_id",
            "meta_page_id",
            "meta_page_name",
            "meta_leadgen_subscribed",
            "tax_id",
            "tax_id_label",
            "taxes",
            "ticket_prefix",
            "default_ticket_priority",
            "allow_customer_portal_tickets",
            "ticket_visibility_setting",
            "ticket_agents",
            "ticket_groups",
            "ticket_types",
            "ticket_channels",
            "ticket_reply_templates",
            "ticket_round_robin",
            "project_prefix",
            "default_project_view",
            "require_project_approval",
            "project_send_reminder",
            "project_statuses",
            "project_categories",
            "office_start_time",
            "office_end_time",
            "auto_clock_out_time",
            "late_mark_after_minutes",
            "half_day_start_time",
            "half_day_late_mark_after_minutes",
            "allow_shift_change_request",
            "save_clock_in_location",
            "allow_self_clock_in",
            "auto_clock_in_first_sign_in",
            "clock_in_location_radius_check",
            "office_latitude",
            "office_longitude",
            "office_radius_meters",
            "allow_clock_in_outside_shift",
            "clock_in_ip_address_check",
            "send_monthly_attendance_report",
            "email_report_role",
            "week_starts_from",
            "attendance_reminder_status",
            "employee_shifts",
            "weekend_policy",
            "shift_rotations",
            "automated_shifts",
            "default_leave_quota",
            "allow_half_day_leaves",
            "require_leave_approval",
            "leave_count_from",
            "reporting_manager_leave_approval_role",
            "leave_types",
            "allow_employee_invite",
            "default_new_user_role",
            "roles",
            "lead_prefix",
            "default_lead_status",
            "lead_assignment_round_robin",
            "lead_sources",
            "lead_pipelines",
            "deal_pipelines",
            "deal_agents",
            "deal_categories",
            "lead_round_robin_agents",
            "require_time_log_approval",
            "allow_manual_time_entry",
            "default_billable_rate",
            "timelog_stop_timer_after_shift",
            "timelog_send_tracker_reminders",
            "timelog_send_daily_report",
            "timelog_report_roles",
            "task_default_priority",
            "task_require_due_date",
            "task_allow_subtasks",
            "task_auto_assign_creator",
            "task_reminder_before_days",
            "task_reminder_on_due_day",
            "task_reminder_after_days",
            "task_default_status_filter",
            "task_board_default_length",
            "task_client_visible_fields",
            "module_crm_enabled",
            "module_hr_enabled",
            "module_finance_enabled",
            "module_projects_enabled",
            "module_attendance_enabled",
            "module_tickets_enabled",
            "module_events_enabled",
            "module_notice_board_enabled",
            "custom_links",
            "email_letterhead_enabled",
            "email_letterhead_mode",
            "email_letterhead_logo",
            "effective_letterhead_logo",
            "email_letterhead_accent_color",
            "email_letterhead_tagline",
            "email_letterhead_signature",
            "email_letterhead_footer",
        )
        read_only_fields = ("id", "slug", "status", "trial_ends_at", "is_trial_active", "created_at", "effective_letterhead_logo")

    def get_effective_letterhead_logo(self, obj):
        request = self.context.get("request")
        raw_logo = getattr(obj, "email_letterhead_logo", "") or ""
        if not raw_logo:
            try:
                raw_logo = obj.invoice_settings.invoice_logo or ""
            except Exception:
                raw_logo = ""
        return _resolve_media_url(raw_logo, request) if raw_logo else None

    def to_internal_value(self, data):
        ret = super().to_internal_value(data)
        if "email_letterhead_logo" in ret and ret["email_letterhead_logo"]:
            ret["email_letterhead_logo"] = _normalize_media_url(ret["email_letterhead_logo"])
        return ret

    def to_representation(self, instance):
        ret = super().to_representation(instance)
        roles_data = ret.get("roles") or []
        # Calculate real member counts from the database
        users = instance.users.all()
        
        # Update the members count for matching roles
        for r in roles_data:
            role_id = r.get("id")
            if not role_id:
                continue
                
            if role_id == "admin":
                r["members"] = users.filter(models.Q(role="admin") | models.Q(role="owner")).count()
            elif role_id == "manager":
                r["members"] = users.filter(models.Q(role="manager") | models.Q(can_manage_team=True)).count()
            elif role_id == "employee":
                r["members"] = users.filter(role__in=["staff", "employee"]).count()
            elif role_id == "client":
                r["members"] = users.filter(role__in=["customer", "client"]).count()
            else:
                r["members"] = users.filter(role=role_id).count()

        ret["roles"] = roles_data
        if ret.get("email_letterhead_logo"):
            ret["email_letterhead_logo"] = _resolve_media_url(
                ret["email_letterhead_logo"], self.context.get("request")
            ) or ""

        # Security: mask secret keys if they exist
        if ret.get("stripe_secret_key"):
            secret = ret["stripe_secret_key"]
            if len(secret) > 8:
                ret["stripe_secret_key"] = f"{secret[:7]}***{secret[-4:]}"
            else:
                ret["stripe_secret_key"] = "********"
                
        if ret.get("paypal_secret"):
            secret = ret["paypal_secret"]
            if len(secret) > 8:
                ret["paypal_secret"] = f"{secret[:4]}***{secret[-4:]}"
            else:
                ret["paypal_secret"] = "********"

        return ret

class UnitSerializer(serializers.ModelSerializer):
    class Meta:
        model = Unit
        fields = '__all__'
        read_only_fields = ('company',)

class PaymentMethodSerializer(serializers.ModelSerializer):
    class Meta:
        model = PaymentMethod
        fields = '__all__'
        read_only_fields = ('company',)

def normalize_template_id(value: str | None, default: str = "template1") -> str:
    val = (value or "").strip()
    if not val:
        return default
    if val.startswith("template_") and val[9:].isdigit():
        return f"template{val[9:]}"
    return val


class InvoiceSettingsSerializer(serializers.ModelSerializer):
    invoice_logo = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    authorised_signatory_signature = serializers.CharField(required=False, allow_null=True, allow_blank=True)

    class Meta:
        model = InvoiceSettings
        fields = '__all__'
        read_only_fields = ('company',)

    def _get_absolute_url(self, stored_url):
        return _resolve_media_url(stored_url, self.context.get('request'))

    def _normalize_url(self, url):
        return _normalize_media_url(url)

    def to_internal_value(self, data):
        ret = super().to_internal_value(data)
        # Normalize logo and signature URLs before saving to DB
        if 'invoice_logo' in ret:
            ret['invoice_logo'] = self._normalize_url(ret['invoice_logo'])
        if 'authorised_signatory_signature' in ret:
            ret['authorised_signatory_signature'] = self._normalize_url(ret['authorised_signatory_signature'])
        return ret

    def to_representation(self, instance):
        ret = super().to_representation(instance)
        ret['template_id'] = normalize_template_id(ret.get('template_id'))
        if ret.get('invoice_logo'):
            ret['invoice_logo'] = self._get_absolute_url(ret['invoice_logo'])
        if ret.get('authorised_signatory_signature'):
            ret['authorised_signatory_signature'] = self._get_absolute_url(ret['authorised_signatory_signature'])
        return ret



class PublicInvoiceSettingsSerializer(serializers.ModelSerializer):
    invoice_logo = serializers.SerializerMethodField()
    authorised_signatory_signature = serializers.SerializerMethodField()

    class Meta:
        model = InvoiceSettings
        # Exclude internal-only configuration fields from public invoice/quote payloads
        exclude = (
            'id',
            'company',
            'send_reminder_before_days',
            'send_reminder_after_days',
            'quickbooks_sync_status',
            'share_templates',
            'purchase_order_terms',
            'purchase_order_delivery_address',
        )
        read_only_fields = [f.name for f in InvoiceSettings._meta.fields]

    def to_representation(self, instance):
        ret = super().to_representation(instance)
        ret['template_id'] = normalize_template_id(ret.get('template_id'))
        return ret

    def _get_absolute_url(self, stored_url):
        if not stored_url:
            return None
        # External URLs (S3, Supabase, CDN) are already fully-qualified — return as-is.
        if stored_url.startswith(('http://', 'https://')):
            return stored_url
        request = self.context.get('request')
        if request is not None:
            return request.build_absolute_uri(stored_url)
        return stored_url

    def get_invoice_logo(self, obj):
        return self._get_absolute_url(obj.invoice_logo)

    def get_authorised_signatory_signature(self, obj):
        return self._get_absolute_url(obj.authorised_signatory_signature)

