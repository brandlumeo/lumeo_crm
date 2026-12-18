import re
from django.contrib.auth import get_user_model
from django.db.models import Q
from rest_framework import serializers

from companies.models import Company
from companies.serializers import normalize_template_id, PublicInvoiceSettingsSerializer
from .models import Customer, Deal, Lead, Note, Task, Activity, Attachment, Product, Quote, QuoteLineItem, QuoteTemplate, Invoice, InvoiceLineItem, InvoicePayment, CustomFieldDefinition, WorkflowRule, WorkflowSequence, WorkflowStep, WorkflowRun, SMTPConfig, EmailTemplate, WebhookSubscription, WebhookDeliveryLog, EmailAccount, EmailMessage, CalendarAccount, BookingLink, Campaign, Ticket, TicketComment, Order, OrderItem, DeliveryNote, DeliveryNoteItem, Event, Notice, ServiceCategory, Project, Timesheet, Vendor, PurchaseOrder, PurchaseOrderItem, Bill, BillItem, BillPayment, WhatsAppMessage, Income



User = get_user_model()


def _company_users_queryset(company_id):
    return User.objects.filter(
        Q(company_id=company_id)
        | Q(workspace_memberships__company_id=company_id, workspace_memberships__is_active=True)
    ).distinct()


class CompanySummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Company
        fields = (
            "id", "name", "slug", "status", "currency",
            "company_email", "company_website",
            "invoice_template", "invoice_logo", "invoice_terms", "invoice_other_information",
            "show_client_name", "show_client_company_name", "show_client_email", "show_client_phone", "show_client_address",
            "show_tax_number_on_invoice", "show_sender_tax_number", "show_receiver_tax_number",
            "show_project_on_invoice", "show_status_on_invoice", "hsn_sac_code_show", "show_hsn_sac_code",
            "show_tax_calculation_message", "authorised_signatory_signature", "show_authorised_signatory",
            "invoice_language", "invoice_prefix", "quote_prefix", "default_tax_rate",
            "address_line1", "address_line2", "city", "state", "postal_code", "country",
            "tax_id", "tax_id_label", "taxes"
        )
    
    invoice_template = serializers.SerializerMethodField()
    invoice_logo = serializers.SerializerMethodField()
    invoice_terms = serializers.SerializerMethodField()
    invoice_other_information = serializers.SerializerMethodField()
    show_client_name = serializers.SerializerMethodField()
    show_client_company_name = serializers.SerializerMethodField()
    show_client_email = serializers.SerializerMethodField()
    show_client_phone = serializers.SerializerMethodField()
    show_client_address = serializers.SerializerMethodField()
    show_tax_number_on_invoice = serializers.SerializerMethodField()
    show_sender_tax_number = serializers.SerializerMethodField()
    show_receiver_tax_number = serializers.SerializerMethodField()
    show_project_on_invoice = serializers.SerializerMethodField()
    show_status_on_invoice = serializers.SerializerMethodField()
    hsn_sac_code_show = serializers.SerializerMethodField()
    show_hsn_sac_code = serializers.SerializerMethodField()
    show_tax_calculation_message = serializers.SerializerMethodField()
    authorised_signatory_signature = serializers.SerializerMethodField()
    show_authorised_signatory = serializers.SerializerMethodField()
    invoice_language = serializers.SerializerMethodField()
    invoice_prefix = serializers.SerializerMethodField()
    quote_prefix = serializers.SerializerMethodField()
    default_tax_rate = serializers.SerializerMethodField()

    def _get_setting(self, obj, field_name, default=None):
        try:
            settings = obj.invoice_settings
        except Exception:
            settings = None
        if settings:
            # Map legacy Company field names to canonical InvoiceSettings field names
            mapping = {
                'invoice_template': 'template_id',
                'invoice_language': 'language',
                'show_tax_number_on_invoice': 'show_sender_tax_number',
                'hsn_sac_code_show': 'show_hsn_sac_code',
            }
            mapped_name = mapping.get(field_name, field_name)
            return getattr(settings, mapped_name, default)
        return default

    def _build_absolute_url(self, stored_url):
        """Return the correct public URL for a stored logo/signature value.

        External http/https URLs (S3, Supabase, CDN) are already fully-qualified
        and must be returned unchanged. Only legacy relative /media/... paths need
        to be prefixed with the backend origin.
        """
        if not stored_url:
            return None
        if stored_url.startswith(('http://', 'https://')):
            return stored_url
        request = self.context.get('request')
        if request is not None:
            return request.build_absolute_uri(stored_url)
        return stored_url

    def get_invoice_template(self, obj): return normalize_template_id(self._get_setting(obj, 'invoice_template', 'template1'))
    def get_invoice_logo(self, obj): return self._build_absolute_url(self._get_setting(obj, 'invoice_logo'))
    def get_invoice_terms(self, obj): return self._get_setting(obj, 'invoice_terms')
    def get_invoice_other_information(self, obj): return self._get_setting(obj, 'invoice_other_information')
    def get_show_client_name(self, obj): return self._get_setting(obj, 'show_client_name', True)
    def get_show_client_company_name(self, obj): return self._get_setting(obj, 'show_client_company_name', True)
    def get_show_client_email(self, obj): return self._get_setting(obj, 'show_client_email', True)
    def get_show_client_phone(self, obj): return self._get_setting(obj, 'show_client_phone', True)
    def get_show_client_address(self, obj): return self._get_setting(obj, 'show_client_address', True)
    def get_show_tax_number_on_invoice(self, obj): return self._get_setting(obj, 'show_tax_number_on_invoice', False)
    def get_show_sender_tax_number(self, obj): return self._get_setting(obj, 'show_sender_tax_number', False)
    def get_show_receiver_tax_number(self, obj): return self._get_setting(obj, 'show_receiver_tax_number', False)
    def get_show_project_on_invoice(self, obj): return self._get_setting(obj, 'show_project_on_invoice', True)
    def get_show_status_on_invoice(self, obj): return self._get_setting(obj, 'show_status_on_invoice', True)
    def get_hsn_sac_code_show(self, obj): return self._get_setting(obj, 'hsn_sac_code_show', False)
    def get_show_hsn_sac_code(self, obj): return self._get_setting(obj, 'show_hsn_sac_code', False)
    def get_show_tax_calculation_message(self, obj): return self._get_setting(obj, 'show_tax_calculation_message', False)
    def get_authorised_signatory_signature(self, obj): return self._build_absolute_url(self._get_setting(obj, 'authorised_signatory_signature'))
    def get_show_authorised_signatory(self, obj): return self._get_setting(obj, 'show_authorised_signatory', False)
    def get_invoice_language(self, obj): return self._get_setting(obj, 'invoice_language', 'en')
    def get_invoice_prefix(self, obj): return self._get_setting(obj, 'invoice_prefix', 'INV-')
    def get_quote_prefix(self, obj): return self._get_setting(obj, 'estimate_prefix', 'QT-')
    def get_default_tax_rate(self, obj): return self._get_setting(obj, 'default_tax_rate', 0.0)


class UserSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("id", "username", "email", "first_name", "last_name", "role")





class CompanyScopedSerializer(serializers.ModelSerializer):
    company = CompanySummarySerializer(read_only=True)
    company_id = serializers.PrimaryKeyRelatedField(
        source="company",
        queryset=Company.objects.all(),
        write_only=True,
        required=False,
    )

    def validate(self, attrs):
        attrs = super().validate(attrs)
        request = self.context.get("request")
        user = getattr(request, "user", None)

        if user is None or not user.is_authenticated:
            return attrs

        requested_company = attrs.get("company")
        current_company = getattr(self.instance, "company", None)

        if self.instance is not None and requested_company and requested_company != current_company:
            raise serializers.ValidationError(
                {"company_id": "Changing company on an existing record is not allowed."}
            )

        if user.is_superuser:
            resolved_company = requested_company or current_company or user.company
            if resolved_company is None:
                raise serializers.ValidationError(
                    {"company_id": "Company is required for this operation."}
                )
        else:
            if user.company_id is None:
                raise serializers.ValidationError(
                    {"company_id": "Authenticated user is not assigned to a company."}
                )
            if requested_company and requested_company != user.company:
                raise serializers.ValidationError(
                    {"company_id": "You can only create or update records in your own company."}
                )
            resolved_company = user.company

        attrs["company"] = resolved_company
        self.validate_company_relations(attrs, resolved_company)

        # Validate custom fields if the model has custom_data
        model_class = self.Meta.model
        has_custom_data = any(f.name == "custom_data" for f in model_class._meta.get_fields())
        if has_custom_data:
            model_name = model_class.__name__.lower()
            custom_fields = CustomFieldDefinition.objects.filter(company=resolved_company, model_name=model_name)
            
            custom_data = attrs.get("custom_data", {})
            if self.instance:
                existing = self.instance.custom_data or {}
                custom_data = {**existing, **custom_data}
            
            for cf in custom_fields:
                val = custom_data.get(cf.name)
                if cf.required and (val is None or val == ""):
                    raise serializers.ValidationError(
                        {cf.label: "This field is required."}
                    )
                if val is not None and val != "":
                    if cf.field_type == CustomFieldDefinition.FieldType.NUMBER:
                        try:
                            float(val)
                        except ValueError:
                            raise serializers.ValidationError(
                                {cf.label: "Must be a valid number."}
                            )
                    elif cf.field_type == CustomFieldDefinition.FieldType.BOOLEAN:
                        if not isinstance(val, bool) and str(val).lower() not in ("true", "false", "1", "0"):
                            raise serializers.ValidationError(
                                {cf.label: "Must be a boolean value (Yes/No)."}
                            )
            
            attrs["custom_data"] = custom_data

        return attrs

    def validate_company_relations(self, attrs, company):
        return attrs

class ServiceCategorySerializer(CompanyScopedSerializer):
    class Meta:
        model = ServiceCategory
        fields = ("id", "company", "company_id", "name", "color", "created_at")
        read_only_fields = ("company", "company_id", "created_at")

class LeadSerializer(CompanyScopedSerializer):
    assigned_to = UserSummarySerializer(read_only=True)
    assigned_to_id = serializers.PrimaryKeyRelatedField(
        source="assigned_to",
        queryset=User.objects.none(),
        write_only=True,
        required=False,
        allow_null=True,
    )
    categories = ServiceCategorySerializer(many=True, read_only=True)
    category_ids = serializers.PrimaryKeyRelatedField(
        source="categories",
        queryset=ServiceCategory.objects.none(),
        many=True,
        write_only=True,
        required=False
    )

    class Meta:
        model = Lead
        fields = (
            "id",
            "company",
            "company_id",
            "name",
            "email",
            "mobile",
            "source",
            "status",
            "quality",
            "assigned_to",
            "assigned_to_id",
            "custom_data",
            "score",
            "score_rationale",
            "categories",
            "category_ids",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "updated_at", "score", "score_rationale")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        user = getattr(request, "user", None)

        if user and user.is_authenticated:
            if user.is_superuser:
                self.fields["assigned_to_id"].queryset = User.objects.all()
                self.fields["category_ids"].child_relation.queryset = ServiceCategory.objects.all()
            elif user.company_id is not None:
                self.fields["assigned_to_id"].queryset = _company_users_queryset(user.company_id)
                self.fields["category_ids"].child_relation.queryset = ServiceCategory.objects.filter(
                    company_id=user.company_id
                )

    def validate_company_relations(self, attrs, company):
        assigned_to = attrs.get("assigned_to", getattr(self.instance, "assigned_to", None))
        if assigned_to and not assigned_to.has_company_access(company.id):
            raise serializers.ValidationError(
                {"assigned_to_id": "Assigned user must belong to the same company."}
            )
        
        categories = attrs.get("categories")
        if categories:
            for cat in categories:
                if cat.company_id != company.id:
                    raise serializers.ValidationError(
                        {"category_ids": "Categories must belong to the same company."}
                    )
        return attrs

    def create(self, validated_data):
        instance = super().create(validated_data)
        if instance.assigned_to:
            from notifications.tasks import notify_lead_assigned
            notify_lead_assigned.delay(instance.id, instance.assigned_to.id)
        return instance

    def update(self, instance, validated_data):
        old_assigned = instance.assigned_to
        updated_instance = super().update(instance, validated_data)
        new_assigned = updated_instance.assigned_to
        if new_assigned and new_assigned != old_assigned:
            from notifications.tasks import notify_lead_assigned
            notify_lead_assigned.delay(updated_instance.id, new_assigned.id)
        return updated_instance


class CustomerSerializer(CompanyScopedSerializer):
    has_portal_access = serializers.SerializerMethodField()
    tax_id = serializers.CharField(max_length=30, required=False, allow_blank=True, allow_null=True, default="")

    def validate_tax_id(self, value):
        return (value or "").strip()

    class Meta:
        model = Customer
        fields = (
            "id",
            "company",
            "company_id",
            "name",
            "email",
            "phone",
            "currency",
            "tax_id",
            "custom_data",
            "has_portal_access",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at", "has_portal_access")

    def get_has_portal_access(self, obj):
        return obj.user_id is not None


class DealSerializer(CompanyScopedSerializer):
    assigned_to = UserSummarySerializer(read_only=True)
    assigned_to_id = serializers.PrimaryKeyRelatedField(
        source="assigned_to",
        queryset=User.objects.none(),
        write_only=True,
        required=False,
        allow_null=True,
    )

    class Meta:
        model = Deal
        fields = (
            "id",
            "company",
            "company_id",
            "title",
            "amount",
            "stage",
            "expected_close_date",
            "assigned_to",
            "assigned_to_id",
            "deal_category",
            "custom_data",
            "row_order",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        user = getattr(request, "user", None)

        if user and user.is_authenticated:
            if user.is_superuser:
                self.fields["assigned_to_id"].queryset = User.objects.all()
            elif user.company_id is not None:
                self.fields["assigned_to_id"].queryset = _company_users_queryset(user.company_id)

    def validate_company_relations(self, attrs, company):
        assigned_to = attrs.get("assigned_to", getattr(self.instance, "assigned_to", None))
        if assigned_to and not assigned_to.has_company_access(company.id):
            raise serializers.ValidationError(
                {"assigned_to_id": "Assigned user must belong to the same company."}
            )
        return attrs

    def update(self, instance, validated_data):
        old_stage = instance.stage
        updated_instance = super().update(instance, validated_data)
        new_stage = updated_instance.stage
        if new_stage == Deal.Stage.WON and old_stage != Deal.Stage.WON:
            from notifications.tasks import notify_deal_won
            notify_deal_won.delay(updated_instance.id)
            
            # Spawn a project automatically
            try:
                from crm.models import Project, Customer
                import datetime
                
                company = updated_instance.company
                statuses = company.project_statuses
                default_status = "not started"
                if statuses and isinstance(statuses, list):
                    for status_obj in statuses:
                        if status_obj.get("isDefault"):
                            default_status = status_obj.get("name", "not started").lower()
                            break
                            
                # Try to resolve customer
                customer_id = updated_instance.custom_data.get("customer_id")
                customer = None
                if customer_id:
                    customer = Customer.objects.filter(id=customer_id).first()
                            
                project = Project.objects.create(
                    company=company,
                    name=f"Project: {updated_instance.title}",
                    customer=customer,
                    deal=updated_instance,
                    status=default_status,
                )
                if updated_instance.assigned_to:
                    project.members.add(updated_instance.assigned_to)
            except Exception as e:
                print("Failed to auto-spawn project from won deal:", str(e))
                
        return updated_instance


class ProjectSerializer(CompanyScopedSerializer):
    customer = CustomerSerializer(read_only=True)
    deal = DealSerializer(read_only=True)
    members = UserSummarySerializer(many=True, read_only=True)
    member_ids = serializers.PrimaryKeyRelatedField(
        source="members",
        queryset=User.objects.none(),
        many=True,
        write_only=True,
        required=False,
    )
    customer_id = serializers.PrimaryKeyRelatedField(
        source="customer",
        queryset=Customer.objects.none(),
        required=False,
        allow_null=True,
    )
    deal_id = serializers.PrimaryKeyRelatedField(
        source="deal",
        queryset=Deal.objects.none(),
        required=False,
        allow_null=True,
    )
    
    class Meta:
        model = Project
        fields = (
            "id",
            "company",
            "company_id",
            "name",
            "description",
            "customer",
            "customer_id",
            "deal",
            "deal_id",
            "start_date",
            "deadline",
            "status",
            "category",
            "members",
            "member_ids",
            "progress",
            "calculated_progress",
            "custom_data",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at", "calculated_progress")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        user = getattr(request, "user", None)

        if user and user.is_authenticated:
            if user.is_superuser:
                self.fields["member_ids"].child_relation.queryset = User.objects.all()
                self.fields["customer_id"].queryset = Customer.objects.all()
                self.fields["deal_id"].queryset = Deal.objects.all()
            elif user.company_id is not None:
                self.fields["member_ids"].child_relation.queryset = User.objects.filter(company_id=user.company_id)
                self.fields["customer_id"].queryset = Customer.objects.filter(company_id=user.company_id)
                self.fields["deal_id"].queryset = Deal.objects.filter(company_id=user.company_id)

    def validate_company_relations(self, attrs, company):
        return attrs

class TaskSerializer(CompanyScopedSerializer):
    assigned_to = UserSummarySerializer(read_only=True)
    assigned_to_id = serializers.PrimaryKeyRelatedField(
        source="assigned_to",
        queryset=User.objects.none(),
        write_only=True,
        required=False,
        allow_null=True,
    )
    lead_id = serializers.PrimaryKeyRelatedField(
        source="lead",
        queryset=Lead.objects.none(),
        required=False,
        allow_null=True,
    )
    deal_id = serializers.PrimaryKeyRelatedField(
        source="deal",
        queryset=Deal.objects.none(),
        required=False,
        allow_null=True,
    )
    customer_id = serializers.PrimaryKeyRelatedField(
        source="customer",
        queryset=Customer.objects.none(),
        required=False,
        allow_null=True,
    )
    project_id = serializers.PrimaryKeyRelatedField(
        source="project",
        queryset=Project.objects.none(),
        required=False,
        allow_null=True,
    )
    workflow_step_run_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = Task
        fields = (
            "id",
            "company",
            "company_id",
            "title",
            "due_date",
            "status",
            "assigned_to",
            "assigned_to_id",
            "lead_id",
            "deal_id",
            "customer_id",
            "project_id",
            "workflow_step_run_id",
            "row_order",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        user = getattr(request, "user", None)

        if user and user.is_authenticated:
            if user.is_superuser:
                self.fields["assigned_to_id"].queryset = User.objects.all()
                self.fields["lead_id"].queryset = Lead.objects.all()
                self.fields["deal_id"].queryset = Deal.objects.all()
                self.fields["customer_id"].queryset = Customer.objects.all()
                self.fields["project_id"].queryset = Project.objects.all()
            elif user.company_id is not None:
                self.fields["assigned_to_id"].queryset = _company_users_queryset(user.company_id)
                self.fields["lead_id"].queryset = Lead.objects.filter(company_id=user.company_id)
                self.fields["deal_id"].queryset = Deal.objects.filter(company_id=user.company_id)
                self.fields["customer_id"].queryset = Customer.objects.filter(company_id=user.company_id)
                self.fields["project_id"].queryset = Project.objects.filter(company_id=user.company_id)

    def validate_company_relations(self, attrs, company):
        assigned_to = attrs.get("assigned_to", getattr(self.instance, "assigned_to", None))
        if assigned_to and not assigned_to.has_company_access(company.id):
            raise serializers.ValidationError(
                {"assigned_to_id": "Assigned user must belong to the same company."}
            )
        linked_records = {
            "lead_id": attrs.get("lead", getattr(self.instance, "lead", None)),
            "deal_id": attrs.get("deal", getattr(self.instance, "deal", None)),
            "customer_id": attrs.get("customer", getattr(self.instance, "customer", None)),
        }
        if sum(record is not None for record in linked_records.values()) > 1:
            raise serializers.ValidationError(
                {"non_field_errors": ["A task can be linked to at most one CRM record."]}
            )
        for field_name, record in linked_records.items():
            if record and record.company_id != company.id:
                raise serializers.ValidationError(
                    {field_name: "Linked record must belong to the same company."}
                )
        return attrs

class NoteSerializer(CompanyScopedSerializer):
    class Meta:
        model = Note
        fields = (
            "id",
            "company",
            "company_id",
            "content",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

class ActivitySerializer(CompanyScopedSerializer):
    created_by = UserSummarySerializer(read_only=True)
    
    class Meta:
        model = Activity
        fields = (
            "id",
            "company",
            "company_id",
            "lead",
            "deal",
            "customer",
            "project",
            "activity_type",
            "description",
            "call_outcome",
            "call_reason",
            "created_by",
            "is_pinned",
            "created_at",
        )
        read_only_fields = ("id", "created_at", "created_by")

    def create(self, validated_data):
        request = self.context.get("request")
        if request and hasattr(request, "user"):
            validated_data["created_by"] = request.user
        return super().create(validated_data)

class AttachmentSerializer(CompanyScopedSerializer):
    uploaded_by = UserSummarySerializer(read_only=True)
    file = serializers.FileField(write_only=True)
    file_url = serializers.SerializerMethodField()

    class Meta:
        model = Attachment
        fields = (
            "id",
            "company",
            "company_id",
            "lead",
            "deal",
            "customer",
            "file",
            "file_url",
            "file_name",
            "file_size",
            "content_type",
            "uploaded_by",
            "created_at",
        )
        read_only_fields = ("id", "created_at", "uploaded_by", "file_name", "file_size", "content_type", "file_url")

    def get_file_url(self, obj):
        request = self.context.get("request")
        if obj.file and hasattr(obj.file, 'url'):
            if request is not None:
                return request.build_absolute_uri(obj.file.url)
            return obj.file.url
        return None

    def create(self, validated_data):
        request = self.context.get("request")
        if request and hasattr(request, "user"):
            validated_data["uploaded_by"] = request.user
        
        file_obj = validated_data.get('file')
        if file_obj:
            validated_data['file_name'] = file_obj.name
            validated_data['file_size'] = file_obj.size
            validated_data['content_type'] = file_obj.content_type

        return super().create(validated_data)

class ProductSerializer(CompanyScopedSerializer):
    class Meta:
        model = Product
        fields = (
            "id",
            "company",
            "company_id",
            "name",
            "sku",
            "description",
            "price",
            "tax_rate",
            "hsn_sac_code",
            "unit",
            "is_active",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")


GSTIN_RE = r"\d{2}[A-Z]{5}\d{4}[A-Z][A-Z\d]Z[A-Z\d]"
TRN_RE = r"\d{15}"
TAX_ID_MESSAGES = {
    "in_gst": "Enter a valid 15-character GSTIN (e.g. 29ABCDE1234F1Z5).",
    "ae_vat": "Enter a valid 15-digit TRN (e.g. 100123456700003).",
}


def normalize_tax_id(value):
    return re.sub(r"[\s-]", "", value or "").upper()


def tax_id_is_valid(regime, value):
    if not value:
        return True
    if regime == "in_gst":
        return bool(re.fullmatch(GSTIN_RE, value))
    if regime == "ae_vat":
        return bool(re.fullmatch(TRN_RE, value))
    return len(value) <= 30


class LineTaxCategoryMixin:
    """Zero-rated and exempt lines never carry a tax rate."""

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if attrs.get("tax_category") in ("zero", "exempt"):
            attrs["tax_rate"] = 0
        return attrs


class SalesTaxSerializerMixin:
    """Tax system + client tax number for quotes and invoices (see SalesTaxMixin)."""

    SALES_TAX_FIELDS = (
        "tax_regime",
        "customer_tax_id",
        "place_of_supply",
        "supply_type",
        "reverse_charge",
        "reverse_charge_amount",
        "discount_type",
        "discount_value",
        "discount_amount",
        "cgst_amount",
        "sgst_amount",
        "igst_amount",
    )
    SALES_TAX_READ_ONLY = ("reverse_charge_amount", "discount_amount", "cgst_amount", "sgst_amount", "igst_amount")

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if "discount_value" in attrs:
            from decimal import Decimal
            d_val = attrs["discount_value"] or Decimal("0.00")
            if d_val < 0:
                raise serializers.ValidationError({"discount_value": "Discount cannot be negative."})
            d_type = attrs.get("discount_type", getattr(self.instance, "discount_type", "flat"))
            if d_type == "percent" and d_val > 100:
                raise serializers.ValidationError({"discount_value": "Percentage discount cannot exceed 100%."})
        if self.instance is None and "tax_regime" not in attrs:
            from .models import Bill
            currency = (attrs.get("currency") or "").upper()
            request = self.context.get("request")
            company = getattr(getattr(request, "user", None), "company", None)
            attrs["tax_regime"] = {"INR": "in_gst", "AED": "ae_vat"}.get(currency) or Bill.default_tax_regime(company)
        regime = attrs.get("tax_regime", getattr(self.instance, "tax_regime", "generic"))

        if "customer_tax_id" in attrs:
            value = normalize_tax_id(attrs["customer_tax_id"])
            if not tax_id_is_valid(regime, value):
                raise serializers.ValidationError({"customer_tax_id": TAX_ID_MESSAGES.get(regime, "Tax number is too long.")})
            attrs["customer_tax_id"] = value
        elif "tax_regime" in attrs and self.instance is not None:
            # Switching tax system invalidates a tax number in the old format.
            if not tax_id_is_valid(regime, self.instance.customer_tax_id):
                attrs["customer_tax_id"] = ""
        if regime != "in_gst" and ("tax_regime" in attrs or "supply_type" in attrs):
            attrs["supply_type"] = "intra"
        return attrs

    @staticmethod
    def fill_customer_tax_defaults(doc):
        customer = getattr(doc, "customer", None)
        if not doc.customer_tax_id and customer is not None and getattr(customer, "tax_id", ""):
            candidate = normalize_tax_id(customer.tax_id)
            if tax_id_is_valid(doc.tax_regime, candidate):
                doc.customer_tax_id = candidate


class QuoteLineItemSerializer(LineTaxCategoryMixin, serializers.ModelSerializer):
    subtotal = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    tax_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    total = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = QuoteLineItem
        fields = (
            "id",
            "product",
            "parent",
            "item_number",
            "is_included",
            "name",
            "description",
            "quantity",
            "unit_price",
            "tax_rate",
            "tax_category",
            "hsn_sac_code",
            "unit",
            "subtotal",
            "tax_amount",
            "total",
        )


class DocumentCurrencyMixin:
    """Resolve a document's currency and exchange rate during validation.

    currency: explicit value > party's preferred currency > company base currency.
    exchange_rate: 1 for base currency; otherwise the value sent by the client,
    or today's rate fetched from the public rate service.
    """

    currency_party_field = "customer"

    def _currency_company(self, attrs):
        request = self.context.get("request")
        company = getattr(getattr(request, "user", None), "company", None)
        return company or attrs.get("company") or getattr(self.instance, "company", None)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        from decimal import Decimal
        from .currency import SUPPORTED_CURRENCIES, company_base_currency, fetch_rate

        # Partial updates that don't touch currency (e.g. status changes) are left alone.
        if self.instance is not None and "currency" not in attrs and "exchange_rate" not in attrs:
            return attrs

        company = self._currency_company(attrs)
        base = company_base_currency(company)

        if "currency" in attrs:
            currency = (attrs.get("currency") or "").strip().upper()
        else:
            currency = (getattr(self.instance, "currency", "") or "").strip().upper()
        if not currency:
            party = attrs.get(self.currency_party_field) or getattr(self.instance, self.currency_party_field, None)
            currency = ((getattr(party, "currency", "") or "").strip().upper()) or base
        if currency not in SUPPORTED_CURRENCIES and currency != base:
            raise serializers.ValidationError({"currency": f"Unsupported currency '{currency}'."})
        attrs["currency"] = currency

        if currency == base:
            attrs["exchange_rate"] = Decimal("1")
            return attrs

        rate = attrs.get("exchange_rate")
        currency_changed = self.instance is None or (self.instance.currency or base).upper() != currency
        # A rate of exactly 1 between two different currencies means "not set".
        if rate is not None and rate > 0 and rate != 1:
            return attrs
        if not currency_changed and self.instance is not None and self.instance.exchange_rate not in (None, 0, 1):
            attrs["exchange_rate"] = self.instance.exchange_rate
            return attrs

        fetched = fetch_rate(currency, base)
        if fetched is None:
            raise serializers.ValidationError({
                "exchange_rate": f"Couldn't fetch the {currency} to {base} rate. Please enter the exchange rate."
            })
        attrs["exchange_rate"] = fetched
        return attrs


class QuoteSerializer(SalesTaxSerializerMixin, DocumentCurrencyMixin, CompanyScopedSerializer):
    quote_number = serializers.CharField(max_length=50, required=False, allow_blank=True)
    items = QuoteLineItemSerializer(many=True, required=False)
    deal_details = DealSerializer(source='deal', read_only=True)
    customer_details = CustomerSerializer(source='customer', read_only=True)
    lead_details = LeadSerializer(source='lead', read_only=True)
    settings = serializers.SerializerMethodField()

    def get_settings(self, obj):
        if not obj.company:
            return None
        try:
            settings = obj.company.invoice_settings
            request = self.context.get('request')
            return PublicInvoiceSettingsSerializer(settings, context={'request': request}).data
        except Exception:
            return None

    class Meta:
        model = Quote
        fields = (
            "id",
            "company",
            "company_id",
            "deal",
            "deal_id",
            "customer",
            "customer_id",
            "lead",
            "lead_id",
            "client_name",
            "client_address",
            "client_phone",
            "duration",
            "overview",
            "payment_schedule",
            "timeline",
            "client_responsibilities",
            "exclusions",
            "terms_conditions",
            "quote_number",
            "title",
            "status",
            "valid_until",
            "content",
            "is_locked",
            "currency",
            "exchange_rate",
            *SalesTaxSerializerMixin.SALES_TAX_FIELDS,
            "subtotal",
            "tax_amount",
            "total",
            "items",
            "public_token",
            "signature_data",
            "signed_at",
            "signed_by_name",
            "signed_by_ip",
            "created_at",
            "updated_at",
            "deal_details",
            "customer_details",
            "lead_details",
            "settings",
        )
        read_only_fields = ("id", "subtotal", "tax_amount", "total", "created_at", "updated_at", "public_token", *SalesTaxSerializerMixin.SALES_TAX_READ_ONLY)

    def validate_quote_number(self, value):
        cleaned = (value or "").strip()
        if self.instance is not None and not cleaned:
            raise serializers.ValidationError("Quote number cannot be blank.")
        if cleaned:
            qs = Quote.objects.filter(quote_number__iexact=cleaned)
            if self.instance is not None:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError(f"Quote number '{cleaned}' already exists.")
        return cleaned

    def create(self, validated_data):
        from django.db import IntegrityError
        from .numbering import next_available_document_number

        items_data = validated_data.pop("items", [])
        request = self.context.get("request")
        user = getattr(request, "user", None)
        company = validated_data.get("company") or (user.company if user and hasattr(user, "company") else None)

        custom_number = (validated_data.get("quote_number") or "").strip()
        if custom_number:
            validated_data["quote_number"] = custom_number
        else:
            validated_data["quote_number"] = next_available_document_number(company, "quote")

        try:
            quote = super().create(validated_data)
        except IntegrityError:
            raise serializers.ValidationError(
                {"quote_number": f"Quote number '{validated_data.get('quote_number')}' already exists."}
            )
        
        for item_data in items_data:
            QuoteLineItem.objects.create(quote=quote, **item_data)

        self.fill_customer_tax_defaults(quote)
        quote.calculate_totals()
        
        if quote.status == Quote.Status.SENT:
            from notifications.tasks import send_quote_email
            send_quote_email.delay(quote.id)
            
        return quote

    def update(self, instance, validated_data):
        # Prevent edits if quote is locked, unless unlocking or changing status
        if instance.is_locked:
            changing_lock = "is_locked" in validated_data
            changing_status = "status" in validated_data
            other_changes = set(validated_data.keys()) - {"is_locked", "status"}
            
            # If it's locked and they are trying to change core content
            if not changing_lock and other_changes:
                from rest_framework.exceptions import ValidationError
                raise ValidationError({"detail": "This Quote is approved and locked. You must unlock it before editing."})
                
        from django.db import IntegrityError
        items_data = validated_data.pop("items", None)
        instance._old_status = instance.status
        try:
            quote = super().update(instance, validated_data)
        except IntegrityError:
            raise serializers.ValidationError(
                {"quote_number": f"Quote number '{validated_data.get('quote_number', instance.quote_number)}' already exists."}
            )
        
        if items_data is not None:
            # Simple replace strategy for line items
            instance.items.all().delete()
            for item_data in items_data:
                QuoteLineItem.objects.create(quote=instance, **item_data)

        self.fill_customer_tax_defaults(quote)
        quote.calculate_totals()
        
        if quote.status == Quote.Status.SENT and getattr(instance, '_old_status', None) != Quote.Status.SENT:
            from notifications.tasks import send_quote_email
            send_quote_email.delay(quote.id)
            
        return quote


class QuoteTemplateSerializer(CompanyScopedSerializer):
    class Meta:
        model = QuoteTemplate
        fields = (
            "id",
            "company",
            "company_id",
            "name",
            "title",
            "duration",
            "overview",
            "items",
            "payment_schedule",
            "timeline",
            "client_responsibilities",
            "exclusions",
            "terms_conditions",
            "is_default",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "company", "created_at", "updated_at")


class InvoiceLineItemSerializer(LineTaxCategoryMixin, serializers.ModelSerializer):
    subtotal = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    tax_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    total = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = InvoiceLineItem
        fields = (
            "id",
            "product",
            "name",
            "description",
            "quantity",
            "unit_price",
            "tax_rate",
            "tax_category",
            "hsn_sac_code",
            "unit",
            "subtotal",
            "tax_amount",
            "total",
        )


class InvoicePaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = InvoicePayment
        fields = (
            "id",
            "invoice",
            "amount",
            "payment_date",
            "payment_method",
            "transaction_id",
            "receipt_number",
            "notes",
            "created_at",
        )
        read_only_fields = ("id", "created_at", "receipt_number")

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if data.get("payment_method") == "Check":
            data["payment_method"] = "Cheque"
        return data


class InvoiceSerializer(SalesTaxSerializerMixin, DocumentCurrencyMixin, CompanyScopedSerializer):
    invoice_number = serializers.CharField(max_length=50, required=False, allow_blank=True)
    items = InvoiceLineItemSerializer(many=True, required=False)
    payments = InvoicePaymentSerializer(many=True, read_only=True)
    deal_details = DealSerializer(source='deal', read_only=True)
    customer_details = CustomerSerializer(source='customer', read_only=True)
    amount_paid = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    amount_due = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    settings = serializers.SerializerMethodField()
    payment_methods = serializers.SerializerMethodField()
    
    def get_settings(self, obj):
        if not obj.company:
            return None
        try:
            settings = obj.company.invoice_settings
            request = self.context.get('request')
            return PublicInvoiceSettingsSerializer(settings, context={'request': request}).data
        except Exception:
            return None

    def get_payment_methods(self, obj):
        from companies.serializers import PaymentMethodSerializer
        methods = obj.company.payment_methods.all()
        return PaymentMethodSerializer(methods, many=True).data

    class Meta:
        model = Invoice
        fields = (
            "id",
            "company",
            "company_id",
            "deal",
            "deal_id",
            "deal_details",
            "customer",
            "customer_id",
            "customer_details",
            "invoice_number",
            "status",
            "issue_date",
            "due_date",
            "notes",
            "terms",
            "currency",
            "exchange_rate",
            *SalesTaxSerializerMixin.SALES_TAX_FIELDS,
            "subtotal",
            "tax_amount",
            "total",
            "amount_paid",
            "amount_due",
            "items",
            "payments",
            "settings",
            "payment_methods",
            "public_token",
            "signature_data",
            "signed_at",
            "signed_by_name",
            "signed_by_ip",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "subtotal", "tax_amount", "total", "created_at", "updated_at", "public_token", "amount_paid", "amount_due", *SalesTaxSerializerMixin.SALES_TAX_READ_ONLY)

    def _resolve_invoice_company(self):
        if self.instance is not None:
            return self.instance.company
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user and getattr(user, "company", None):
            return user.company
        return None

    def validate_invoice_number(self, value):
        cleaned = (value or "").strip()
        if self.instance is not None and not cleaned:
            raise serializers.ValidationError("Invoice number cannot be blank.")
        if cleaned:
            qs = Invoice.objects.filter(invoice_number__iexact=cleaned)
            company = self._resolve_invoice_company()
            if company is not None:
                qs = qs.filter(company=company)
            if self.instance is not None:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError(f"Invoice number '{cleaned}' already exists.")
        return cleaned

    def create(self, validated_data):
        from django.db import IntegrityError
        from .numbering import next_available_document_number

        items_data = validated_data.pop("items", [])
        request = self.context.get("request")
        user = getattr(request, "user", None)
        company = validated_data.get("company") or (user.company if user and hasattr(user, "company") else None)

        if company:
            from datetime import date, timedelta
            try:
                settings = company.invoice_settings
                if 'due_date' not in validated_data and settings.invoice_due_after_days:
                    validated_data['due_date'] = date.today() + timedelta(days=settings.invoice_due_after_days)
                if 'terms' not in validated_data:
                    validated_data['terms'] = settings.invoice_terms
                if 'notes' not in validated_data:
                    validated_data['notes'] = settings.invoice_other_information
            except Exception:
                pass

        custom_number = (validated_data.get("invoice_number") or "").strip()
        if custom_number:
            validated_data["invoice_number"] = custom_number
        else:
            validated_data["invoice_number"] = next_available_document_number(company, "invoice")

        try:
            invoice = super().create(validated_data)
        except IntegrityError:
            raise serializers.ValidationError({"invoice_number": f"Invoice number '{validated_data.get('invoice_number')}' already exists."})
        
        for item_data in items_data:
            InvoiceLineItem.objects.create(invoice=invoice, **item_data)

        self.fill_customer_tax_defaults(invoice)
        invoice.calculate_totals()
        
        if invoice.status == Invoice.Status.SENT:
            from notifications.tasks import send_invoice_email
            send_invoice_email.delay(invoice.id)
            
        return invoice

    def update(self, instance, validated_data):
        from django.db import IntegrityError
        items_data = validated_data.pop("items", None)
        old_status = instance.status
        try:
            invoice = super().update(instance, validated_data)
        except IntegrityError:
            raise serializers.ValidationError({"invoice_number": f"Invoice number '{validated_data.get('invoice_number', instance.invoice_number)}' already exists."})
        
        if items_data is not None:
            # Simple replace strategy for line items
            instance.items.all().delete()
            for item_data in items_data:
                InvoiceLineItem.objects.create(invoice=instance, **item_data)

        self.fill_customer_tax_defaults(invoice)
        invoice.calculate_totals()
        
        if invoice.status == Invoice.Status.SENT and old_status != Invoice.Status.SENT:
            from notifications.tasks import send_invoice_email
            send_invoice_email.delay(invoice.id)
            
        return invoice


class PublicCompanySummarySerializer(serializers.ModelSerializer):
    """Public-safe company header fields for client-facing invoice links."""

    class Meta:
        model = Company
        fields = (
            "id",
            "name",
            "slug",
            "currency",
            "company_email",
            "company_website",
            "address_line1",
            "address_line2",
            "city",
            "state",
            "postal_code",
            "country",
        )


class PublicInvoicePaymentSerializer(serializers.ModelSerializer):
    """Public-safe payment receipt rows (omits internal payment notes)."""

    class Meta:
        model = InvoicePayment
        fields = ("id", "amount", "payment_date", "payment_method", "transaction_id", "receipt_number")

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if data.get("payment_method") == "Check":
            data["payment_method"] = "Cheque"
        return data


class PublicInvoiceSerializer(SalesTaxSerializerMixin, DocumentCurrencyMixin, serializers.ModelSerializer):
    """Public invoice serializer that gates client/project/tax fields by settings and strips internal data."""

    company = PublicCompanySummarySerializer(read_only=True)
    items = InvoiceLineItemSerializer(many=True, read_only=True)
    payments = PublicInvoicePaymentSerializer(many=True, read_only=True)
    deal_details = serializers.SerializerMethodField()
    customer_details = serializers.SerializerMethodField()
    customer_tax_id = serializers.SerializerMethodField()
    amount_paid = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    amount_due = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    settings = serializers.SerializerMethodField()
    payment_methods = serializers.SerializerMethodField()

    class Meta:
        model = Invoice
        fields = (
            "id",
            "company",
            "deal_details",
            "customer_details",
            "invoice_number",
            "status",
            "issue_date",
            "due_date",
            "notes",
            "terms",
            "currency",
            "exchange_rate",
            *SalesTaxSerializerMixin.SALES_TAX_FIELDS,
            "subtotal",
            "tax_amount",
            "total",
            "amount_paid",
            "amount_due",
            "items",
            "payments",
            "settings",
            "payment_methods",
            "public_token",
            "signature_data",
            "signed_at",
            "signed_by_name",
        )

    def _invoice_settings(self, obj):
        if not obj.company:
            return None
        try:
            return obj.company.invoice_settings
        except Exception:
            return None

    def _setting(self, obj, name, default=None):
        s = self._invoice_settings(obj)
        return getattr(s, name, default) if s is not None else default

    def get_settings(self, obj):
        s = self._invoice_settings(obj)
        if not s:
            return None
        request = self.context.get("request")
        data = PublicInvoiceSettingsSerializer(s, context={"request": request}).data
        if not self._setting(obj, "show_sender_tax_number", False):
            data["company_tax_id"] = ""
        return data

    def get_deal_details(self, obj):
        if not self._setting(obj, "show_project_on_invoice", True) or not obj.deal:
            return None
        return {"id": obj.deal.id, "title": obj.deal.title}

    def get_customer_details(self, obj):
        from .utils_pdf import safe_client_company_name

        cust = obj.customer
        if not cust:
            return None
        custom_data = cust.custom_data or {}
        payload = {"id": cust.id}
        if self._setting(obj, "show_client_name", True):
            payload["name"] = cust.name
        if self._setting(obj, "show_client_company_name", True):
            client_co = safe_client_company_name(cust, obj.company, self._invoice_settings(obj))
            if client_co:
                payload["company_name"] = client_co
        if self._setting(obj, "show_client_email", True):
            payload["email"] = cust.email
        if self._setting(obj, "show_client_phone", True):
            payload["phone"] = cust.phone
        if self._setting(obj, "show_client_address", True) and custom_data.get("address"):
            payload["custom_data"] = {"address": custom_data.get("address")}
        else:
            payload["custom_data"] = {}
        return payload

    def get_customer_tax_id(self, obj):
        if not self._setting(obj, "show_receiver_tax_number", False):
            return ""
        return getattr(obj, "customer_tax_id", "") or ""

    def get_payment_methods(self, obj):
        from companies.serializers import PaymentMethodSerializer
        methods = obj.company.payment_methods.all()
        return PaymentMethodSerializer(methods, many=True).data


class CustomFieldDefinitionSerializer(CompanyScopedSerializer):
    class Meta:
        model = CustomFieldDefinition
        fields = (
            "id",
            "company",
            "company_id",
            "model_name",
            "name",
            "label",
            "field_type",
            "required",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")
        validators = []

    def validate(self, attrs):
        attrs = super().validate(attrs)
        
        company = attrs.get('company')
        model_name = attrs.get('model_name')
        name = attrs.get('name')
        
        qs = CustomFieldDefinition.objects.filter(company=company, model_name=model_name, name=name)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
            
        if qs.exists():
            raise serializers.ValidationError({"custom_data": "Failed to create custom field. Make sure the name is unique."})
            
        return attrs


class WorkflowRuleSerializer(CompanyScopedSerializer):
    class Meta:
        model = WorkflowRule
        fields = (
            "id",
            "company",
            "company_id",
            "name",
            "trigger_event",
            "action_type",
            "action_payload",
            "is_active",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def validate(self, attrs):
        attrs = super().validate(attrs)
        
        action_type = attrs.get("action_type") or (self.instance.action_type if self.instance else None)
        action_payload = attrs.get("action_payload") or (self.instance.action_payload if self.instance else None)

        if not action_type:
            raise serializers.ValidationError({"action_type": "This field is required."})

        if action_payload is None:
            action_payload = {}

        if action_type == WorkflowRule.ActionType.CREATE_TASK:
            if "task_title" not in action_payload or not str(action_payload["task_title"]).strip():
                raise serializers.ValidationError(
                    {"action_payload": "task_title is required for 'create_task' action."}
                )
            try:
                action_payload["due_days_offset"] = int(action_payload.get("due_days_offset", 1))
            except (ValueError, TypeError):
                raise serializers.ValidationError(
                    {"action_payload": "due_days_offset must be an integer."}
                )

        elif action_type == WorkflowRule.ActionType.SEND_NOTIFICATION:
            if "notification_title" not in action_payload or not str(action_payload["notification_title"]).strip():
                raise serializers.ValidationError(
                    {"action_payload": "notification_title is required for 'send_notification' action."}
                )
            if "notification_body" not in action_payload or not str(action_payload["notification_body"]).strip():
                raise serializers.ValidationError(
                    {"action_payload": "notification_body is required for 'send_notification' action."}
                )

        attrs["action_payload"] = action_payload
        return attrs


class WorkflowStepSerializer(serializers.ModelSerializer):
    email_template_id = serializers.PrimaryKeyRelatedField(
        source="email_template",
        queryset=EmailTemplate.objects.none(),
        required=False,
        allow_null=True,
    )
    email_template_name = serializers.CharField(source="email_template.name", read_only=True)

    class Meta:
        model = WorkflowStep
        fields = (
            "id",
            "order",
            "delay_minutes",
            "action_type",
            "action_payload",
            "email_template_id",
            "email_template_name",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at", "email_template_name")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        user = getattr(request, "user", None)

        if user and user.is_authenticated:
            if user.is_superuser:
                self.fields["email_template_id"].queryset = EmailTemplate.objects.all()
            elif user.company_id is not None:
                self.fields["email_template_id"].queryset = EmailTemplate.objects.filter(
                    company_id=user.company_id
                )

    def validate(self, attrs):
        attrs = super().validate(attrs)
        action_type = attrs.get("action_type") or getattr(self.instance, "action_type", None)
        action_payload = attrs.get("action_payload")
        if action_payload is None:
            action_payload = getattr(self.instance, "action_payload", {}) if self.instance else {}

        if action_type == WorkflowStep.ActionType.CREATE_TASK:
            if not str(action_payload.get("task_title", "")).strip():
                raise serializers.ValidationError(
                    {"action_payload": "task_title is required for 'create_task' action."}
                )
            try:
                action_payload["due_days_offset"] = int(action_payload.get("due_days_offset", 0))
            except (ValueError, TypeError):
                raise serializers.ValidationError(
                    {"action_payload": "due_days_offset must be an integer."}
                )
        elif action_type == WorkflowStep.ActionType.SEND_NOTIFICATION:
            if not str(action_payload.get("notification_title", "")).strip():
                raise serializers.ValidationError(
                    {"action_payload": "notification_title is required for 'send_notification' action."}
                )
            if not str(action_payload.get("notification_body", "")).strip():
                raise serializers.ValidationError(
                    {"action_payload": "notification_body is required for 'send_notification' action."}
                )
        elif action_type == WorkflowStep.ActionType.SEND_EMAIL:
            email_template = attrs.get("email_template", getattr(self.instance, "email_template", None))
            if not email_template and not str(action_payload.get("subject", "")).strip():
                raise serializers.ValidationError(
                    {"action_payload": "subject is required for 'send_email' when no email template is selected."}
                )
            if not email_template and not str(action_payload.get("body", "")).strip():
                raise serializers.ValidationError(
                    {"action_payload": "body is required for 'send_email' when no email template is selected."}
                )

        attrs["action_payload"] = action_payload
        return attrs


class WorkflowSequenceSerializer(CompanyScopedSerializer):
    steps = WorkflowStepSerializer(many=True)

    class Meta:
        model = WorkflowSequence
        fields = (
            "id",
            "company",
            "company_id",
            "name",
            "trigger_event",
            "stop_on_statuses",
            "steps",
            "is_active",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def validate(self, attrs):
        attrs = super().validate(attrs)
        stop_on_statuses = attrs.get(
            "stop_on_statuses",
            getattr(self.instance, "stop_on_statuses", ["won", "lost"]),
        )
        valid_lead_statuses = {choice for choice, _label in Lead.Status.choices}
        invalid_statuses = sorted(set(stop_on_statuses or []) - valid_lead_statuses)
        if invalid_statuses:
            raise serializers.ValidationError(
                {"stop_on_statuses": f"Invalid lead status values: {', '.join(invalid_statuses)}"}
            )

        steps = attrs.get("steps")
        if steps is None and self.instance is None:
            raise serializers.ValidationError({"steps": "At least one step is required."})
        if steps is not None and len(steps) == 0:
            raise serializers.ValidationError({"steps": "At least one step is required."})

        company = attrs["company"]
        for step in steps or []:
            email_template = step.get("email_template")
            if email_template and email_template.company_id != company.id:
                raise serializers.ValidationError(
                    {"steps": "Each selected email template must belong to the same company as the sequence."}
                )
        return attrs

    def create(self, validated_data):
        steps_data = validated_data.pop("steps", [])
        sequence = WorkflowSequence.objects.create(**validated_data)
        self._replace_steps(sequence, steps_data)
        return sequence

    def update(self, instance, validated_data):
        steps_data = validated_data.pop("steps", None)
        if steps_data is not None and instance.runs.filter(status=WorkflowRun.Status.ACTIVE).exists():
            raise serializers.ValidationError(
                {"steps": "Cannot modify steps while the sequence has active runs."}
            )
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()

        if steps_data is not None:
            self._replace_steps(instance, steps_data)
        return instance

    def _replace_steps(self, sequence, steps_data):
        sequence.steps.all().delete()
        for step_data in steps_data:
            WorkflowStep.objects.create(sequence=sequence, **step_data)


class SMTPConfigSerializer(CompanyScopedSerializer):
    class Meta:
        model = SMTPConfig
        fields = (
            "id",
            "company",
            "company_id",
            "host",
            "port",
            "username",
            "password",
            "use_tls",
            "from_email",
        )
        read_only_fields = ("id",)

    def to_representation(self, instance):
        ret = super().to_representation(instance)
        if "password" in ret:
            ret["password"] = "********"
        return ret


class EmailTemplateSerializer(CompanyScopedSerializer):
    class Meta:
        model = EmailTemplate
        fields = (
            "id",
            "company",
            "company_id",
            "name",
            "subject",
            "body_content",
        )
        read_only_fields = ("id",)


class WebhookSubscriptionSerializer(CompanyScopedSerializer):
    class Meta:
        model = WebhookSubscription
        fields = (
            "id",
            "company",
            "company_id",
            "target_url",
            "secret_token",
            "event_triggers",
            "is_active",
            "created_at",
        )
        read_only_fields = ("id", "created_at")

    def to_representation(self, instance):
        ret = super().to_representation(instance)
        # H10 fix: Never expose the raw HMAC secret after creation.
        # The full token is only available in the database; API always returns a masked value.
        if ret.get("secret_token"):
            ret["secret_token"] = "••••••••"
        return ret


class WebhookDeliveryLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = WebhookDeliveryLog
        fields = (
            "id",
            "subscription",
            "event_type",
            "payload",
            "response_status",
            "response_body",
            "timestamp",
        )
        read_only_fields = fields

class EmailAccountSerializer(CompanyScopedSerializer):
    user = UserSummarySerializer(read_only=True)
    
    class Meta:
        model = EmailAccount
        fields = (
            "id",
            "company",
            "company_id",
            "user",
            "provider",
            "email_address",
            "is_active",
            "created_at",
        )
        read_only_fields = ("id", "created_at")

class EmailMessageSerializer(CompanyScopedSerializer):
    class Meta:
        model = EmailMessage
        fields = (
            "id",
            "company",
            "company_id",
            "account",
            "lead",
            "customer",
            "message_id",
            "thread_id",
            "direction",
            "from_address",
            "to_addresses",
            "cc_addresses",
            "bcc_addresses",
            "subject",
            "body_text",
            "body_html",
            "is_read",
            "received_at",
            "created_at",
        )
        read_only_fields = ("id", "created_at")

class CalendarAccountSerializer(CompanyScopedSerializer):
    user = UserSummarySerializer(read_only=True)

    class Meta:
        model = CalendarAccount
        fields = (
            "id",
            "user",
            "provider",
            "account_email",
            "is_active",
            "sync_conflicts",
            "write_events",
            "location_type",
            "buffer_minutes",
            "minimum_notice_hours",
            "working_hours_start",
            "working_hours_end",
            "created_at",
        )
        read_only_fields = ("id", "user", "created_at")

class TicketCommentSerializer(serializers.ModelSerializer):
    author = UserSummarySerializer(read_only=True)

    class Meta:
        model = TicketComment
        fields = "__all__"
        read_only_fields = ("author", "created_at", "ticket")

    def create(self, validated_data):
        request = self.context.get("request")
        if request and hasattr(request, "user"):
            validated_data["author"] = request.user
            
        comment = super().create(validated_data)
        
        if not comment.is_internal:
            from notifications.tasks import notify_ticket_reply
            notify_ticket_reply.delay(comment.id)
            
        return comment

class TicketSerializer(CompanyScopedSerializer):
    assigned_to = UserSummarySerializer(read_only=True)
    assigned_to_id = serializers.PrimaryKeyRelatedField(
        source="assigned_to",
        queryset=User.objects.none(),
        write_only=True,
        required=False,
        allow_null=True,
    )
    comments = TicketCommentSerializer(many=True, read_only=True)

    class Meta:
        model = Ticket
        fields = (
            "id",
            "company",
            "company_id",
            "customer",
            "subject",
            "description",
            "status",
            "priority",
            "assigned_to",
            "assigned_to_id",
            "comments",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        user = getattr(request, "user", None)

        if user and user.is_authenticated:
            if user.is_superuser:
                self.fields["assigned_to_id"].queryset = User.objects.all()
            elif user.company_id is not None:
                self.fields["assigned_to_id"].queryset = User.objects.filter(
                    company_id=user.company_id
                )

class CampaignSerializer(CompanyScopedSerializer):
    class Meta:
        model = Campaign
        fields = (
            "id",
            "company",
            "company_id",
            "name",
            "subject",
            "from_name",
            "from_email",
            "body_html",
            "status",
            "target_audience",
            "sent_count",
            "failed_count",
            "created_by",
            "created_at",
            "sent_at",
        )
        read_only_fields = ("id", "created_at", "created_by", "sent_at", "sent_count", "failed_count")

    def create(self, validated_data):
        request = self.context.get("request")
        if request and hasattr(request, "user"):
            validated_data["created_by"] = request.user
        return super().create(validated_data)

class BookingLinkSerializer(CompanyScopedSerializer):
    user = UserSummarySerializer(read_only=True)

    class Meta:
        model = BookingLink
        fields = (
            "id",
            "user",
            "slug",
            "name",
            "description",
            "duration_minutes",
            "is_active",
            "created_at",
        )
        read_only_fields = ("id", "user", "created_at")


# ── Orders ───────────────────────────────────────────────────────────────────

from .models import Order, OrderItem, Event, Notice


class OrderItemSerializer(serializers.ModelSerializer):
    subtotal = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    tax_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    total = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = OrderItem
        fields = (
            "id",
            "product",
            "name",
            "description",
            "quantity",
            "unit_price",
            "tax_rate",
            "subtotal",
            "tax_amount",
            "total",
        )


class OrderSerializer(DocumentCurrencyMixin, CompanyScopedSerializer):
    items = OrderItemSerializer(many=True, required=False)
    customer_name = serializers.SerializerMethodField()
    created_by = UserSummarySerializer(read_only=True)

    class Meta:
        model = Order
        fields = (
            "id",
            "company",
            "company_id",
            "customer",
            "customer_name",
            "order_number",
            "status",
            "notes",
            "currency",
            "exchange_rate",
            "subtotal",
            "tax_amount",
            "total",
            "items",
            "created_by",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "order_number", "subtotal", "tax_amount", "total", "created_at", "updated_at", "created_by")

    def get_customer_name(self, obj):
        return obj.customer.name if obj.customer else None

    def create(self, validated_data):
        import uuid
        items_data = validated_data.pop("items", [])
        validated_data["order_number"] = f"ORD-{uuid.uuid4().hex[:8].upper()}"
        request = self.context.get("request")
        if request and hasattr(request, "user"):
            validated_data["created_by"] = request.user
        order = super().create(validated_data)
        for item_data in items_data:
            OrderItem.objects.create(order=order, **item_data)
        order.calculate_totals()
        return order

    def update(self, instance, validated_data):
        items_data = validated_data.pop("items", None)
        order = super().update(instance, validated_data)
        if items_data is not None:
            instance.items.all().delete()
            for item_data in items_data:
                OrderItem.objects.create(order=instance, **item_data)
        order.calculate_totals()
        return order


# ── Events ───────────────────────────────────────────────────────────────────

class EventSerializer(CompanyScopedSerializer):
    organizer = UserSummarySerializer(read_only=True)
    organizer_id = serializers.PrimaryKeyRelatedField(
        source="organizer",
        queryset=User.objects.none(),
        write_only=True,
        required=False,
        allow_null=True,
    )

    class Meta:
        model = Event
        fields = (
            "id",
            "company",
            "company_id",
            "title",
            "description",
            "location",
            "is_virtual",
            "virtual_link",
            "color",
            "event_type",
            "start_time",
            "end_time",
            "organizer",
            "organizer_id",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user and user.is_authenticated:
            if user.is_superuser:
                self.fields["organizer_id"].queryset = User.objects.all()
            elif user.company_id is not None:
                self.fields["organizer_id"].queryset = User.objects.filter(company_id=user.company_id)


# ── Notice Board ─────────────────────────────────────────────────────────────

class NoticeSerializer(CompanyScopedSerializer):
    author = UserSummarySerializer(read_only=True)

    class Meta:
        model = Notice
        fields = (
            "id",
            "company",
            "company_id",
            "title",
            "content",
            "author",
            "is_pinned",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "author", "created_at", "updated_at")

    def create(self, validated_data):
        request = self.context.get("request")
        if request and hasattr(request, "user"):
            validated_data["author"] = request.user
        return super().create(validated_data)


# ── Timesheets ───────────────────────────────────────────────────────────────

class TimesheetSerializer(CompanyScopedSerializer):
    user_display = UserSummarySerializer(source="user", read_only=True)
    project_name = serializers.CharField(source="project.name", read_only=True)
    task_name = serializers.CharField(source="task.title", read_only=True)
    approved_by_display = UserSummarySerializer(source="approved_by", read_only=True)

    project_id = serializers.PrimaryKeyRelatedField(
        source="project", queryset=Project.objects.all(), required=False, allow_null=True, write_only=True
    )
    task_id = serializers.PrimaryKeyRelatedField(
        source="task", queryset=Task.objects.all(), required=False, allow_null=True, write_only=True
    )

    class Meta:
        model = Timesheet
        fields = (
            "id",
            "company",
            "company_id",
            "user",
            "user_display",
            "project",
            "project_id",
            "project_name",
            "task",
            "task_id",
            "task_name",
            "date",
            "hours",
            "description",
            "status",
            "approved_by",
            "approved_by_display",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "user", "approved_by", "created_at", "updated_at")

    def create(self, validated_data):
        request = self.context.get("request")
        if request and hasattr(request, "user"):
            validated_data["user"] = request.user
        return super().create(validated_data)

    def update(self, instance, validated_data):
        request = self.context.get("request")
        status = validated_data.get("status")
        
        # If status is being changed to approved or rejected, set the approver
        if status in [Timesheet.Status.APPROVED, Timesheet.Status.REJECTED]:
            if instance.status != status and request and hasattr(request, "user"):
                validated_data["approved_by"] = request.user
        # If reverted to draft or submitted, clear approver
        elif status in [Timesheet.Status.DRAFT, Timesheet.Status.SUBMITTED]:
            if instance.status != status:
                validated_data["approved_by"] = None

        return super().update(instance, validated_data)


class VendorSerializer(serializers.ModelSerializer):
    class Meta:
        model = Vendor
        fields = "__all__"
        read_only_fields = ("company", "created_at", "updated_at")


class PurchaseOrderItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = PurchaseOrderItem
        fields = ("id", "description", "quantity", "unit_price", "tax_rate", "total")


class PurchaseOrderSerializer(DocumentCurrencyMixin, serializers.ModelSerializer):
    currency_party_field = "vendor"
    items = PurchaseOrderItemSerializer(many=True, required=False)
    vendor_details = VendorSerializer(source="vendor", read_only=True)
    assigned_to_details = UserSummarySerializer(source="assigned_to", read_only=True)

    class Meta:
        model = PurchaseOrder
        fields = "__all__"
        read_only_fields = ("company", "created_at", "updated_at", "po_number")
        
    def create(self, validated_data):
        items_data = validated_data.pop("items", [])
        request = self.context.get("request")
        user = request.user if request else None
        company = user.company if hasattr(user, "company") else None
        
        # Auto generate PO number
        prefix = "PO"
        separator = "-"
        digits = 5
        if user and hasattr(user, "company"):
            try:
                settings = user.company.invoice_settings
                prefix = settings.purchase_order_prefix or "PO"
                separator = settings.purchase_order_separator or "-"
                digits = settings.purchase_order_digits or 5
                
                if 'terms_conditions' not in validated_data:
                    validated_data['terms_conditions'] = settings.purchase_order_terms
                if 'delivery_address' not in validated_data:
                    validated_data['delivery_address'] = settings.purchase_order_delivery_address
            except Exception:
                pass
                
        base_count = PurchaseOrder.objects.filter(company=company).count() if company else 0
        
        if separator and prefix.endswith(separator):
            prefix = prefix[:-len(separator)]
            
        while True:
            next_number = str(base_count + 1).zfill(digits)
            test_number = f"{prefix}{separator}{next_number}"
            if not PurchaseOrder.objects.filter(company=company, po_number=test_number).exists():
                validated_data["po_number"] = test_number
                break
            base_count += 1
            
        purchase_order = PurchaseOrder.objects.create(**validated_data)
        
        for item_data in items_data:
            PurchaseOrderItem.objects.create(purchase_order=purchase_order, **item_data)
            
        return purchase_order

    def update(self, instance, validated_data):
        items_data = validated_data.pop("items", None)
        purchase_order = super().update(instance, validated_data)
        
        # Update items if provided
        if items_data is not None:
            # Simple approach: delete existing and recreate
            instance.items.all().delete()
            for item_data in items_data:
                PurchaseOrderItem.objects.create(purchase_order=instance, **item_data)
                
        return purchase_order


class BillPaymentSerializer(serializers.ModelSerializer):
    created_by_name = serializers.SerializerMethodField()
    payment_method_display = serializers.CharField(source="get_payment_method_display", read_only=True)

    class Meta:
        model = BillPayment
        fields = (
            "id",
            "bill",
            "amount",
            "payment_date",
            "payment_method",
            "payment_method_display",
            "transaction_id",
            "receipt",
            "notes",
            "created_by",
            "created_by_name",
            "created_at",
        )
        read_only_fields = ("created_by", "created_at")

    def get_created_by_name(self, obj):
        if obj.created_by:
            return obj.created_by.get_full_name() or obj.created_by.email
        return "System"


class BillItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = BillItem
        fields = ("id", "description", "hsn_sac_code", "quantity", "unit_price", "tax_rate", "tax_category", "total")
        read_only_fields = ("total",)

    def validate(self, attrs):
        # Zero-rated and exempt lines never carry a tax rate.
        if attrs.get("tax_category") in ("zero", "exempt"):
            attrs["tax_rate"] = 0
        return attrs


class BillSerializer(DocumentCurrencyMixin, serializers.ModelSerializer):
    currency_party_field = "vendor"
    items = BillItemSerializer(many=True, required=False)
    payments = BillPaymentSerializer(many=True, read_only=True)
    vendor_details = VendorSerializer(source="vendor", read_only=True)
    purchase_order_details = PurchaseOrderSerializer(source="purchase_order", read_only=True)
    category_display = serializers.CharField(source="get_category_display", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    supply_type_display = serializers.CharField(source="get_supply_type_display", read_only=True)
    tax_regime_display = serializers.CharField(source="get_tax_regime_display", read_only=True)
    tds_section_display = serializers.CharField(source="get_tds_section_display", read_only=True)
    is_overdue = serializers.SerializerMethodField()
    days_overdue = serializers.SerializerMethodField()

    class Meta:
        model = Bill
        fields = "__all__"
        # Every money figure except discount, round-off and TDS rate is derived
        # server-side from the line items in Bill.recalculate_totals().
        read_only_fields = (
            "company", "created_at", "updated_at", "bill_number", "amount_paid", "amount_due",
            "subtotal", "taxable_amount", "cgst_amount", "sgst_amount", "igst_amount",
            "tax_amount", "total_amount", "tds_amount", "net_payable", "reverse_charge_amount",
        )

    GSTIN_RE = r"\d{2}[A-Z]{5}\d{4}[A-Z][A-Z\d]Z[A-Z\d]"
    TRN_RE = r"\d{15}"

    @classmethod
    def tax_id_is_valid(cls, regime, value):
        if not value:
            return True
        if regime == Bill.TaxRegime.IN_GST:
            return bool(re.fullmatch(cls.GSTIN_RE, value))
        if regime == Bill.TaxRegime.AE_VAT:
            return bool(re.fullmatch(cls.TRN_RE, value))
        return len(value) <= 30

    def validate(self, attrs):
        attrs = super().validate(attrs)
        request = self.context.get("request")
        company = getattr(getattr(request, "user", None), "company", None)
        vendor = attrs.get("vendor") or getattr(self.instance, "vendor", None)
        po = attrs.get("purchase_order", getattr(self.instance, "purchase_order", None))
        if vendor is not None and company is not None and vendor.company_id != company.id:
            raise serializers.ValidationError({"vendor": "Vendor not found."})
        if po is not None:
            if company is not None and po.company_id != company.id:
                raise serializers.ValidationError({"purchase_order": "Purchase order not found."})
            if vendor is not None and po.vendor_id != vendor.id:
                raise serializers.ValidationError({"purchase_order": "This purchase order belongs to a different vendor."})
        tds_section = attrs.get("tds_section", getattr(self.instance, "tds_section", ""))
        tds_rate = attrs.get("tds_rate", getattr(self.instance, "tds_rate", 0)) or 0
        if tds_section and not (0 < tds_rate <= 30):
            raise serializers.ValidationError({"tds_rate": "TDS rate must be between 0 and 30%."})

        if self.instance is None and "tax_regime" not in attrs:
            attrs["tax_regime"] = Bill.default_tax_regime(company)
        regime = attrs.get("tax_regime", getattr(self.instance, "tax_regime", Bill.TaxRegime.GENERIC))

        if "vendor_tax_id" in attrs:
            value = re.sub(r"[\s-]", "", attrs["vendor_tax_id"] or "").upper()
            if not self.tax_id_is_valid(regime, value):
                message = {
                    Bill.TaxRegime.IN_GST: "Enter a valid 15-character GSTIN (e.g. 29ABCDE1234F1Z5).",
                    Bill.TaxRegime.AE_VAT: "Enter a valid 15-digit TRN (e.g. 100123456700003).",
                }.get(regime, "Tax number is too long.")
                raise serializers.ValidationError({"vendor_tax_id": message})
            attrs["vendor_tax_id"] = value
        return attrs

    def _fill_vendor_defaults(self, bill):
        if not bill.vendor_tax_id and bill.vendor_id and bill.vendor.tax_id:
            candidate = re.sub(r"[\s-]", "", bill.vendor.tax_id).upper()
            if candidate and self.tax_id_is_valid(bill.tax_regime, candidate):
                bill.vendor_tax_id = candidate

    def _save_items_and_totals(self, bill, items_data):
        if items_data is not None:
            bill.items.all().delete()
            for item_data in items_data:
                BillItem.objects.create(bill=bill, **item_data)
        self._fill_vendor_defaults(bill)
        bill.recalculate_totals()
        bill.save()
        if bill.payments.exists():
            # Re-apply recorded payments against the new net payable (also fixes status).
            BillPayment.recalculate_bill_totals(bill)
            bill.refresh_from_db()
        return bill
        
    def to_internal_value(self, data):
        import json
        if hasattr(data, 'copy'):
            data = data.copy()
        if 'items' in data and isinstance(data['items'], str):
            try:
                data['items'] = json.loads(data['items'])
            except Exception:
                pass
        return super().to_internal_value(data)

    def get_is_overdue(self, obj):
        from django.utils import timezone
        if obj.due_date and obj.status not in [Bill.Status.PAID, Bill.Status.CANCELLED]:
            return obj.due_date < timezone.localdate()
        return False

    def get_days_overdue(self, obj):
        from django.utils import timezone
        if obj.due_date and obj.status not in [Bill.Status.PAID, Bill.Status.CANCELLED]:
            delta = (timezone.localdate() - obj.due_date).days
            return max(0, delta)
        return 0

    def create(self, validated_data):
        from django.db import transaction
        items_data = validated_data.pop("items", [])
        with transaction.atomic():
            validated_data["bill_number"] = Bill.next_bill_number(validated_data.get("company"))
            bill = super().create(validated_data)
            return self._save_items_and_totals(bill, items_data)

    def update(self, instance, validated_data):
        from django.db import transaction
        items_data = validated_data.pop("items", None)
        with transaction.atomic():
            bill = super().update(instance, validated_data)
            return self._save_items_and_totals(bill, items_data)


class WhatsAppMessageSerializer(CompanyScopedSerializer):
    class Meta:
        model = WhatsAppMessage
        fields = (
            "id",
            "company",
            "company_id",
            "lead",
            "lead_id",
            "message_id",
            "direction",
            "content",
            "status",
            "created_at",
        )
        read_only_fields = ("company", "company_id", "message_id", "created_at", "status")


class IncomeSerializer(serializers.ModelSerializer):
    created_by_name = serializers.SerializerMethodField()
    category_display = serializers.CharField(source="get_category_display", read_only=True)

    class Meta:
        model = Income
        fields = (
            "id",
            "company",
            "title",
            "amount",
            "date",
            "category",
            "category_display",
            "received_from",
            "payment_method",
            "reference",
            "receipt",
            "notes",
            "created_by",
            "created_by_name",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "company", "created_by", "created_at", "updated_at")

    def get_created_by_name(self, obj):
        if obj.created_by:
            name = f"{obj.created_by.first_name} {obj.created_by.last_name}".strip()
            return name if name else obj.created_by.username
        return "System"


class DeliveryNoteItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = DeliveryNoteItem
        fields = ("id", "product", "name", "description", "quantity", "unit", "remarks")


class DeliveryNoteSerializer(CompanyScopedSerializer):
    delivery_note_number = serializers.CharField(max_length=50, required=False, allow_blank=True)
    items = DeliveryNoteItemSerializer(many=True, required=False)
    customer_details = CustomerSerializer(source="customer", read_only=True)
    settings = serializers.SerializerMethodField()
    source_info = serializers.SerializerMethodField()
    created_by_name = serializers.SerializerMethodField()

    def get_settings(self, obj):
        if not obj.company:
            return None
        try:
            settings = obj.company.invoice_settings
            request = self.context.get("request")
            return PublicInvoiceSettingsSerializer(settings, context={"request": request}).data
        except Exception:
            return None

    def get_source_info(self, obj):
        if obj.source_invoice_id and obj.source_invoice:
            return {"type": "invoice", "id": obj.source_invoice_id, "number": obj.source_invoice.invoice_number}
        if obj.source_quote_id and obj.source_quote:
            return {"type": "quote", "id": obj.source_quote_id, "number": obj.source_quote.quote_number}
        if obj.source_order_id and obj.source_order:
            return {"type": "order", "id": obj.source_order_id, "number": obj.source_order.order_number}
        return None

    def get_created_by_name(self, obj):
        if obj.created_by:
            name = f"{obj.created_by.first_name} {obj.created_by.last_name}".strip()
            return name if name else obj.created_by.username
        return None

    class Meta:
        model = DeliveryNote
        fields = (
            "id",
            "company",
            "company_id",
            "customer",
            "customer_id",
            "customer_details",
            "customer_name",
            "customer_email",
            "customer_phone",
            "source_invoice",
            "source_quote",
            "source_order",
            "source_info",
            "delivery_note_number",
            "reference_number",
            "delivery_date",
            "delivery_address",
            "status",
            "driver_name",
            "vehicle_number",
            "notes",
            "terms",
            "public_token",
            "delivered_by_name",
            "received_by_name",
            "received_at",
            "receiver_signature",
            "items",
            "settings",
            "created_by_name",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "public_token", "created_at", "updated_at")
        validators = []

    def _resolve_company(self):
        if self.instance is not None:
            return self.instance.company
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user and getattr(user, "company", None):
            return user.company
        return None

    def validate_delivery_note_number(self, value):
        cleaned = (value or "").strip()
        if self.instance is not None and not cleaned:
            raise serializers.ValidationError("Delivery note number cannot be blank.")
        if cleaned:
            qs = DeliveryNote.objects.filter(delivery_note_number__iexact=cleaned)
            company = self._resolve_company()
            if company is not None:
                qs = qs.filter(company=company)
            if self.instance is not None:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError(f"Delivery note number '{cleaned}' already exists.")
        return cleaned

    def create(self, validated_data):
        from django.db import IntegrityError
        items_data = validated_data.pop("items", [])
        request = self.context.get("request")
        user = getattr(request, "user", None)
        company = validated_data.get("company") or (user.company if user and hasattr(user, "company") else None)
        if user and not validated_data.get("created_by"):
            validated_data["created_by"] = user

        # Snapshot customer details if linked customer provided without explicit contact fields
        customer = validated_data.get("customer")
        if customer:
            if not validated_data.get("customer_name"):
                validated_data["customer_name"] = customer.name
            if not validated_data.get("customer_email"):
                validated_data["customer_email"] = customer.email
            if not validated_data.get("customer_phone"):
                validated_data["customer_phone"] = customer.phone
            if not validated_data.get("delivery_address") and isinstance(customer.custom_data, dict):
                validated_data["delivery_address"] = customer.custom_data.get("address", "") or ""

        custom_number = (validated_data.get("delivery_note_number") or "").strip()
        if custom_number:
            validated_data["delivery_note_number"] = custom_number
        else:
            base_count = DeliveryNote.objects.filter(company=company).count() if company else 0
            while True:
                candidate = f"DN-{str(base_count + 1).zfill(5)}"
                dup_qs = DeliveryNote.objects.filter(delivery_note_number__iexact=candidate)
                if company is not None:
                    dup_qs = dup_qs.filter(company=company)
                if not dup_qs.exists():
                    validated_data["delivery_note_number"] = candidate
                    break
                base_count += 1

        try:
            note = super().create(validated_data)
        except IntegrityError:
            raise serializers.ValidationError(
                {"delivery_note_number": f"Delivery note number '{validated_data.get('delivery_note_number')}' already exists."}
            )

        for item_data in items_data:
            DeliveryNoteItem.objects.create(delivery_note=note, **item_data)
        return note

    def update(self, instance, validated_data):
        from django.db import IntegrityError
        items_data = validated_data.pop("items", None)
        try:
            note = super().update(instance, validated_data)
        except IntegrityError:
            raise serializers.ValidationError(
                {"delivery_note_number": f"Delivery note number '{validated_data.get('delivery_note_number')}' already exists."}
            )
        if items_data is not None:
            note.items.all().delete()
            for item_data in items_data:
                DeliveryNoteItem.objects.create(delivery_note=note, **item_data)
        return note

