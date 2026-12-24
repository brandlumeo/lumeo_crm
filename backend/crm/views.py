import re
from decimal import Decimal, InvalidOperation

from django.shortcuts import get_object_or_404
from django.utils import timezone as dj_timezone
from django.utils.dateparse import parse_date
from rest_framework.filters import OrderingFilter, SearchFilter
from django_filters.rest_framework import DjangoFilterBackend, FilterSet, IsoDateTimeFilter
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.viewsets import ModelViewSet
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from django.db.models import Q

from rest_framework.decorators import action
from .models import Customer, Deal, Lead, Note, Task, Activity, Attachment, Product, Quote, QuoteTemplate, Invoice, CustomFieldDefinition, WorkflowRule, WorkflowSequence, SMTPConfig, EmailTemplate, WebhookSubscription, WebhookDeliveryLog, Campaign, Ticket, TicketComment, Order, DeliveryNote, DeliveryNoteItem, Event, Notice, ServiceCategory, Project, Timesheet, Vendor, PurchaseOrder, Bill, BillPayment, WhatsAppMessage, Income
from companies.models import Unit, PaymentMethod, InvoiceSettings
from companies.serializers import UnitSerializer, PaymentMethodSerializer, InvoiceSettingsSerializer
from .permissions import CompanyRBACPermission, AdminOnlyRBACPermission
from .serializers import (
    CustomerSerializer,
    DealSerializer,
    LeadSerializer,
    NoteSerializer,
    TaskSerializer,
    ActivitySerializer,
    AttachmentSerializer,
    ProductSerializer,
    QuoteSerializer,
    QuoteTemplateSerializer,
    InvoiceSerializer,
    CustomFieldDefinitionSerializer,
    WorkflowRuleSerializer,
    WorkflowSequenceSerializer,
    SMTPConfigSerializer,
    EmailTemplateSerializer,
    WebhookSubscriptionSerializer,
    WebhookDeliveryLogSerializer,
    CampaignSerializer,
    TicketSerializer,
    TicketCommentSerializer,
    OrderSerializer,
    DeliveryNoteSerializer,
    EventSerializer,
    NoticeSerializer,
    ServiceCategorySerializer,
    ProjectSerializer,
    TimesheetSerializer,
    VendorSerializer,
    PurchaseOrderSerializer,
    BillSerializer,
    BillItemSerializer,
    WhatsAppMessageSerializer,
    IncomeSerializer,
)
from .emailing import send_crm_email


class CompanyScopedModelViewSet(ModelViewSet):
    permission_classes = [CompanyRBACPermission]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]

    def get_queryset(self):
        queryset = self.queryset
        user = self.request.user

        if user.company_id is None:
            return queryset.none()

        queryset = queryset.filter(company_id=user.company_id)

        if hasattr(user, 'role') and user.role == "CUSTOMER":
            customer = getattr(user, 'customer_profile', None)
            if not customer:
                return queryset.none()
                
            model_name = self.queryset.model.__name__
            if model_name == "Customer":
                return queryset.filter(id=customer.id)
            elif model_name == "Invoice":
                return queryset.filter(customer=customer)
            elif model_name == "Ticket":
                return queryset.filter(customer=customer)
            elif model_name == "TicketComment":
                return queryset.filter(ticket__customer=customer)
            elif model_name == "Attachment":
                return queryset.filter(customer=customer)
            elif model_name == "Project":
                return queryset.filter(customer=customer)
            else:
                return queryset.none()

        return queryset

    def perform_create(self, serializer):
        user = self.request.user
        if not user.is_superuser and user.company_id is None:
            raise PermissionDenied("Authenticated user is not assigned to a company.")
            
        if user.company_id is not None:
            try:
                company = user.company
                subscription = getattr(company, "subscription", None)
                if subscription:
                    limits = subscription.plan_limits
                    model_name = self.queryset.model.__name__
                    if model_name == "Lead":
                        max_leads = limits.get("max_leads", 0)
                        current_leads = self.queryset.model.objects.filter(company=company).count()
                        if current_leads >= max_leads:
                            raise PermissionDenied(f"Lead limit reached. Your plan allows up to {max_leads} leads.")
                    elif model_name == "Deal":
                        max_deals = limits.get("max_deals", 0)
                        current_deals = self.queryset.model.objects.filter(company=company).count()
                        if current_deals >= max_deals:
                            raise PermissionDenied(f"Deal limit reached. Your plan allows up to {max_deals} deals.")
            except PermissionDenied:
                raise
            except Exception:
                pass

        save_kwargs = {}
        if hasattr(user, 'role') and user.role == "CUSTOMER":
            customer = getattr(user, 'customer_profile', None)
            if not customer:
                raise PermissionDenied("No customer profile associated with this account.")
            
            model_name = self.queryset.model.__name__
            if model_name in ["Ticket", "Attachment"]:
                save_kwargs["customer"] = customer
            save_kwargs["company"] = user.company
        else:
            save_kwargs['company'] = user.company
            
        instance = serializer.save(**save_kwargs)
        if hasattr(self, '_convert_lead_to_deal') and getattr(instance, 'status', None) == "won" and not getattr(instance, 'deal', None):
            self._convert_lead_to_deal(instance)

    def filter_queryset(self, queryset):
        queryset = super().filter_queryset(queryset)
        return self.apply_business_filters(queryset)

    def apply_business_filters(self, queryset):
        return queryset

    def _filter_by_assignee(self, queryset):
        assigned_to = self.request.query_params.get("assigned_to")
        if assigned_to:
            queryset = queryset.filter(assigned_to_id=assigned_to)
        return queryset

    def _filter_by_date_range(self, queryset, field_name):
        date_from = self.request.query_params.get(f"{field_name}_from")
        date_to = self.request.query_params.get(f"{field_name}_to")

        if date_from:
            parsed_from = parse_date(date_from)
            if parsed_from:
                queryset = queryset.filter(**{f"{field_name}__gte": parsed_from})

        if date_to:
            parsed_to = parse_date(date_to)
            if parsed_to:
                queryset = queryset.filter(**{f"{field_name}__lte": parsed_to})

        return queryset

    def _filter_by_decimal_range(self, queryset, field_name):
        min_value = self.request.query_params.get(f"min_{field_name}")
        max_value = self.request.query_params.get(f"max_{field_name}")

        if min_value:
            try:
                queryset = queryset.filter(**{f"{field_name}__gte": Decimal(min_value)})
            except (ArithmeticError, InvalidOperation, ValueError):
                pass

        if max_value:
            try:
                queryset = queryset.filter(**{f"{field_name}__lte": Decimal(max_value)})
            except (ArithmeticError, InvalidOperation, ValueError):
                pass

        return queryset

class WhatsAppMessageViewSet(CompanyScopedModelViewSet):
    queryset = WhatsAppMessage.objects.all()
    serializer_class = WhatsAppMessageSerializer
    filterset_fields = ["lead", "direction", "status"]
    
    @action(detail=False, methods=['post'])
    def send_message(self, request):
        company = request.user.company
        lead_id = request.data.get('lead_id')
        content = request.data.get('content')
        
        if not lead_id or not content:
            return Response({"error": "lead_id and content are required"}, status=status.HTTP_400_BAD_REQUEST)
            
        try:
            lead = Lead.objects.get(id=lead_id, company=company)
        except Lead.DoesNotExist:
            return Response({"error": "Lead not found"}, status=status.HTTP_404_NOT_FOUND)
            
        if not company.whatsapp_access_token or not company.whatsapp_phone_number_id:
            return Response({"error": "WhatsApp credentials not configured for this workspace"}, status=status.HTTP_400_BAD_REQUEST)
            
        import requests
        
        url = f"https://graph.facebook.com/v19.0/{company.whatsapp_phone_number_id}/messages"
        headers = {
            "Authorization": f"Bearer {company.whatsapp_access_token}",
            "Content-Type": "application/json"
        }
        payload = {
            "messaging_product": "whatsapp",
            "to": lead.mobile,
            "type": "text",
            "text": {"body": content}
        }
        
        try:
            response = requests.post(url, headers=headers, json=payload)
            response_data = response.json()
            
            if response.status_code == 200:
                message_id = response_data.get('messages', [{}])[0].get('id', 'unknown')
                
                # Save to database
                wa_msg = WhatsAppMessage.objects.create(
                    company=company,
                    lead=lead,
                    message_id=message_id,
                    direction='outbound',
                    content=content,
                    status='sent',
                    raw_payload=response_data
                )
                
                return Response(WhatsAppMessageSerializer(wa_msg).data, status=status.HTTP_200_OK)
            else:
                return Response({"error": "Failed to send via Meta API", "details": response_data}, status=status.HTTP_400_BAD_REQUEST)
                
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @action(detail=False, methods=['post'])
    def disconnect(self, request):
        company = request.user.company
        if company:
            company.whatsapp_access_token = ""
            company.whatsapp_phone_number_id = ""
            company.whatsapp_business_account_id = ""
            company.save(update_fields=[
                'whatsapp_access_token',
                'whatsapp_phone_number_id',
                'whatsapp_business_account_id'
            ])
            # Delete stored WhatsApp messages for this company
            WhatsAppMessage.objects.filter(company=company).delete()
            # Also clean up test leads with personal numbers if any
            Lead.objects.filter(company=company, mobile__icontains='8137025202').delete()
            Lead.objects.filter(company=company, name__icontains='Test Lead Shamil').delete()
        return Response({"status": "disconnected", "message": "WhatsApp integration and personal messages removed successfully."})

class ServiceCategoryViewSet(CompanyScopedModelViewSet):
    permission_classes = [IsAuthenticated, AdminOnlyRBACPermission]
    queryset = ServiceCategory.objects.all()
    serializer_class = ServiceCategorySerializer
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    search_fields = ["name"]
    ordering_fields = ["name", "created_at"]
    ordering = ["name"]
    pagination_class = None

class LeadViewSet(CompanyScopedModelViewSet):
    permission_module = "Leads"
    serializer_class = LeadSerializer
    queryset = Lead.objects.select_related("company", "assigned_to").prefetch_related("categories")
    search_fields = ("name", "email", "assigned_to__username")
    ordering_fields = ("created_at", "updated_at", "name", "status")
    ordering = ("-created_at",)

    def apply_business_filters(self, queryset):
        status_value = self.request.query_params.get("status")
        if status_value:
            queryset = queryset.filter(status=status_value)

        return self._filter_by_assignee(queryset)

    def perform_update(self, serializer):
        old_quality = getattr(self.get_object(), "quality", None)
        instance = serializer.save()
        # Sync the deal stage if a deal is linked
        if instance.deal and instance.deal.stage != instance.status:
            instance.deal.stage = instance.status
            instance.deal.save(update_fields=["stage"])
        # Auto convert to deal if status changed to won and no deal exists
        elif instance.status == "won" and not instance.deal:
            self._convert_lead_to_deal(instance)
            
        # Trigger Meta Conversion Leads quality feedback if quality changed
        if instance.quality != old_quality and instance.quality in ["high_quality", "low_quality"]:
            from .webhooks import send_meta_lead_quality_event
            send_meta_lead_quality_event(instance)
            
    def _convert_lead_to_deal(self, lead):
        # Create Customer
        from crm.models import Customer, Deal
        customer, created = Customer.objects.get_or_create(
            company=lead.company,
            email=lead.email,
            defaults={
                "name": lead.name,
                "phone": lead.mobile or "",
                "custom_data": lead.custom_data,
            }
        )
        
        # Determine first deal stage
        first_stage = "prospect"
        pipelines = lead.company.deal_pipelines or []
        if pipelines and isinstance(pipelines, list) and len(pipelines) > 0:
            first_stage = pipelines[0].get("name", "Prospect").lower()
            
        # Create Deal
        deal_custom_data = dict(lead.custom_data)
        deal_custom_data["customer_id"] = customer.id
        
        deal = Deal.objects.create(
            company=lead.company,
            title=f"{lead.name} Deal",
            amount=0.00,
            stage=first_stage,
            assigned_to=lead.assigned_to,
            custom_data=deal_custom_data,
        )
        
        # Mark lead as won/converted and link deal
        lead.status = "won"  # Ensure it matches the Won status
        lead.deal = deal
        lead.save(update_fields=["status", "deal"])
        return customer, deal

    @action(detail=True, methods=["post"])
    def predictive_score(self, request, pk=None):
        lead = self.get_object()
        
        # Mocking an AI predictive scoring logic
        import random
        import time
        
        # Simulate processing time for realism
        time.sleep(1.5)
        
        # Generate a semi-realistic score based on lead data presence
        base_score = 30
        rationale_points = []
        
        if lead.email:
            base_score += 15
            rationale_points.append("Has valid email address.")
            
        if lead.mobile:
            base_score += 10
            rationale_points.append("Has mobile number provided.")
            
        if lead.custom_data:
            base_score += 15
            rationale_points.append(f"Contains {len(lead.custom_data)} custom data points.")
            
        if lead.assigned_to:
            base_score += 10
            rationale_points.append("Lead is actively assigned to a rep.")
            
        if lead.status in ["contacted", "qualified"]:
            base_score += 15
            rationale_points.append("Lead is in an engaged stage.")
            
        # Add random jitter to seem dynamic
        final_score = min(100, base_score + random.randint(-10, 15))
        
        # Combine rationale
        if final_score >= 80:
            rationale = "High conversion likelihood. " + " ".join(rationale_points)
        elif final_score >= 50:
            rationale = "Moderate potential. " + " ".join(rationale_points)
        else:
            rationale = "Low engagement signals. Missing key profile data."
            
        lead.score = final_score
        lead.score_rationale = rationale
        lead.save(update_fields=["score", "score_rationale"])
        
        return Response(LeadSerializer(lead, context={"request": request}).data)

    @action(detail=True, methods=["post"])
    def convert(self, request, pk=None):
        lead = self.get_object()
        
        if lead.deal:
            return Response({"error": "Lead is already converted to a deal.", "deal_id": lead.deal.id}, status=400)
            
        customer, deal = self._convert_lead_to_deal(lead)
        
        return Response({
            "message": "Lead converted successfully.",
            "customer_id": customer.id,
            "deal_id": deal.id,
        })

    @action(detail=False, methods=["post"], url_path="import-csv")
    def import_csv(self, request):
        import csv
        import io
        
        file_obj = request.FILES.get("file")
        if not file_obj:
            return Response({"error": "No file provided"}, status=400)
            
        if not file_obj.name.endswith(".csv"):
            return Response({"error": "File must be a CSV"}, status=400)
            
        try:
            csv_file = io.StringIO(file_obj.read().decode('utf-8'))
            reader = csv.DictReader(csv_file)
            
            created_count = 0
            company = request.user.company
            subscription = getattr(company, "subscription", None)
            max_leads = float("inf")
            if subscription:
                max_leads = subscription.plan_limits.get("max_leads", 0)
                
            current_leads = Lead.objects.filter(company=company).count()

            for row in reader:
                if current_leads + created_count >= max_leads:
                    break
                
                name = row.get("Name", row.get("name", "")).strip()
                email = row.get("Email", row.get("email", "")).strip()
                if not name and not email:
                    continue
                
                Lead.objects.create(
                    company=company,
                    name=name,
                    email=email,
                    status=row.get("Status", row.get("status", "new")).lower() or "new",
                )
                created_count += 1
                
            message = "success" if (current_leads + created_count < max_leads) else "Partial success: Lead limit reached."
            return Response({"status": message, "imported": created_count})
        except Exception as e:
            return Response({"error": f"Failed to parse CSV: {str(e)}"}, status=400)

    @action(detail=False, methods=["get"], url_path="export-csv")
    def export_csv(self, request):
        import csv
        from django.http import HttpResponse
        
        queryset = self.filter_queryset(self.get_queryset())
        
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="leads_export.csv"'
        
        writer = csv.writer(response)
        writer.writerow(["ID", "Name", "Email", "Status", "Score", "Created At"])
        
        from django.utils import timezone
        for lead in queryset:
            # Format as DD-MMM-YYYY to prevent Excel from masking as ######## on narrow columns
            if lead.created_at:
                local_dt = timezone.localtime(lead.created_at)
                created_str = local_dt.strftime("%d-%b-%Y %I:%M %p")
            else:
                created_str = ""
                
            writer.writerow([
                lead.id,
                lead.name,
                lead.email,
                lead.status,
                lead.score,
                created_str
            ])
            return response

class ExchangeRateView(APIView):
    """GET ?from=AED[&to=INR] -> today's rate (to defaults to the company currency)."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from .currency import SUPPORTED_CURRENCIES, company_base_currency, fetch_rate
        source = (request.query_params.get("from") or "").upper()
        target = (request.query_params.get("to") or company_base_currency(getattr(request.user, "company", None))).upper()
        if source not in SUPPORTED_CURRENCIES or (target not in SUPPORTED_CURRENCIES and len(target) != 3):
            return Response({"error": "Unsupported currency."}, status=400)
        rate = fetch_rate(source, target)
        if rate is None:
            return Response({"error": "Rate service unavailable. Enter the rate manually."}, status=503)
        return Response({"from": source, "to": target, "rate": str(rate)})


class BillViewSet(CompanyScopedModelViewSet):
    serializer_class = BillSerializer
    queryset = Bill.objects.select_related("vendor", "purchase_order").prefetch_related("items", "payments", "payments__created_by")
    search_fields = ("bill_number", "vendor_reference", "vendor__name", "notes", "category")
    ordering_fields = ("bill_date", "due_date", "bill_number", "total_amount", "amount_due", "amount_paid")
    ordering = ("-bill_date",)
    
    def apply_business_filters(self, queryset):
        from django.utils import timezone
        status = self.request.query_params.get("status")
        vendor_id = self.request.query_params.get("vendor") or self.request.query_params.get("vendor_id")
        category = self.request.query_params.get("category")
        is_overdue = self.request.query_params.get("is_overdue")
        
        if status:
            if status == "overdue":
                queryset = queryset.filter(due_date__lt=timezone.localdate()).exclude(status__in=[Bill.Status.PAID, Bill.Status.CANCELLED])
            else:
                queryset = queryset.filter(status=status)
        elif is_overdue == "true":
            queryset = queryset.filter(due_date__lt=timezone.localdate()).exclude(status__in=[Bill.Status.PAID, Bill.Status.CANCELLED])

        if vendor_id:
            queryset = queryset.filter(vendor_id=vendor_id)
        if category:
            queryset = queryset.filter(category=category)
            
        return queryset

    @action(detail=False, methods=["get"], url_path="kpis")
    def kpis(self, request):
        company = request.user.company
        if not company:
            return Response({"error": "No company assigned"}, status=status.HTTP_400_BAD_REQUEST)
        from django.utils import timezone
        from django.db.models import Sum, Count, Q
        from datetime import timedelta
        today = timezone.localdate()
        next_7_days = today + timedelta(days=7)
        
        bills = Bill.objects.filter(company=company)
        unpaid_bills = bills.exclude(status__in=[Bill.Status.PAID, Bill.Status.CANCELLED])
        
        from .currency import in_base
        total_outstanding = unpaid_bills.aggregate(total=Sum(in_base('amount_due')))['total'] or 0

        overdue_qs = unpaid_bills.filter(due_date__lt=today)
        overdue_agg = overdue_qs.aggregate(total=Sum(in_base('amount_due')), count=Count('id'))
        overdue_amount = overdue_agg['total'] or 0
        overdue_count = overdue_agg['count'] or 0
        
        due_7_days = unpaid_bills.filter(due_date__gte=today, due_date__lte=next_7_days).aggregate(total=Sum(in_base('amount_due')))['total'] or 0
        
        month_start = today.replace(day=1)
        paid_this_month = BillPayment.objects.filter(
            bill__company=company,
            payment_date__gte=month_start,
            payment_date__lte=today
        ).aggregate(total=Sum(in_base('amount', 'bill__exchange_rate')))['total'] or 0
        
        counts = bills.aggregate(
            total=Count('id'),
            draft=Count('id', filter=Q(status=Bill.Status.DRAFT)),
            open=Count('id', filter=Q(status=Bill.Status.OPEN)),
            partial=Count('id', filter=Q(status=Bill.Status.PARTIAL)),
            paid=Count('id', filter=Q(status=Bill.Status.PAID)),
            cancelled=Count('id', filter=Q(status=Bill.Status.CANCELLED)),
        )
        
        return Response({
            "total_outstanding": float(total_outstanding),
            "overdue_amount": float(overdue_amount),
            "overdue_count": overdue_count,
            "due_next_7_days": float(due_7_days),
            "paid_this_month": float(paid_this_month),
            "counts": {
                "all": counts['total'] or 0,
                "draft": counts['draft'] or 0,
                "open": counts['open'] or 0,
                "partial": counts['partial'] or 0,
                "paid": counts['paid'] or 0,
                "cancelled": counts['cancelled'] or 0,
                "overdue": overdue_count,
            }
        })

    @action(detail=True, methods=["post"], url_path="record-payment")
    def record_payment(self, request, pk=None):
        bill = self.get_object()
        amount = request.data.get("amount")
        if not amount:
            return Response({"error": "Payment amount is required."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            from decimal import Decimal
            amount_dec = Decimal(str(amount))
            if amount_dec <= 0:
                return Response({"error": "Payment amount must be greater than zero."}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"error": f"Invalid amount: {str(e)}"}, status=status.HTTP_400_BAD_REQUEST)

        from django.utils import timezone
        payment_date = request.data.get("payment_date") or timezone.localdate()
        payment_method = request.data.get("payment_method") or BillPayment.PaymentMethod.BANK_TRANSFER
        transaction_id = request.data.get("transaction_id", "")
        notes = request.data.get("notes", "")

        payment = BillPayment(
            bill=bill,
            amount=amount_dec,
            payment_date=payment_date,
            payment_method=payment_method,
            transaction_id=transaction_id,
            notes=notes,
            created_by=request.user if request.user.is_authenticated else None,
        )
        if "receipt" in request.FILES:
            payment.receipt = request.FILES["receipt"]
        payment.save()

        bill.refresh_from_db()
        return Response(BillSerializer(bill).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["delete"], url_path=r"payments/(?P<payment_id>\d+)")
    def delete_payment(self, request, pk=None, payment_id=None):
        bill = self.get_object()
        try:
            payment = bill.payments.get(id=payment_id)
            payment.delete()
            bill.refresh_from_db()
            return Response(BillSerializer(bill).data)
        except BillPayment.DoesNotExist:
            return Response({"error": "Payment record not found."}, status=status.HTTP_404_NOT_FOUND)

    @action(detail=True, methods=["get"], url_path="pdf")
    def pdf(self, request, pk=None):
        bill = self.get_object()
        return generate_pdf_response(bill, doc_type="Bill")

    @action(detail=True, methods=["post"])
    def change_status(self, request, pk=None):
        bill = self.get_object()
        new_status = request.data.get("status")
        if new_status in dict(Bill.Status.choices):
            bill.status = new_status
            bill.save()
            return Response({"status": "success", "new_status": new_status})
        return Response({"error": "Invalid status"}, status=status.HTTP_400_BAD_REQUEST)

class UnitViewSet(CompanyScopedModelViewSet):
    queryset = Unit.objects.all()
    serializer_class = UnitSerializer
    search_fields = ["name"]

class PaymentMethodViewSet(CompanyScopedModelViewSet):
    queryset = PaymentMethod.objects.all()
    serializer_class = PaymentMethodSerializer
    search_fields = ["title"]

class InvoiceSettingsViewSet(CompanyScopedModelViewSet):
    queryset = InvoiceSettings.objects.all()
    serializer_class = InvoiceSettingsSerializer
    
class CustomerViewSet(CompanyScopedModelViewSet):
    permission_module = "Clients"
    serializer_class = CustomerSerializer
    queryset = Customer.objects.select_related("company")
    search_fields = ("name", "email", "phone")
    ordering_fields = ("created_at", "updated_at", "name", "email")
    ordering = ("name",)

    def apply_business_filters(self, queryset):
        email = self.request.query_params.get("email")
        if email:
            queryset = queryset.filter(email__icontains=email)

        return queryset

    @action(detail=True, methods=["post"], url_path="invite-portal")
    def invite_portal(self, request, pk=None):
        customer = self.get_object()
        
        if customer.user:
            return Response({"error": "Customer already has a portal account."}, status=400)
            
        from django.contrib.auth import get_user_model
        import string
        import random
        
        User = get_user_model()
        
        existing_user = User.objects.filter(email=customer.email).first()
        if existing_user:
            if existing_user.company != customer.company:
                return Response({"error": "This email is already registered in another workspace. Please use a different email."}, status=400)
            
            customer.user = existing_user
            customer.save(update_fields=["user"])
            
            try:
                from accounts.emails import build_premium_email
                from django.conf import settings
                
                portal_url = "https://lumeo.estgrp.in/login"
                text_content = (
                    f"Hello {customer.name},\n\n"
                    f"Your existing portal account has been linked to a new customer profile at {customer.company.name}.\n\n"
                    f"You can log in at: {portal_url}\n"
                    f"Email: {existing_user.email}\n"
                    f"Password: (Your existing password)\n\n"
                    f"Best regards,\n{customer.company.name}"
                )
                
                html_msg = f"""
                    <p>Hello <strong>{customer.name}</strong>,</p>
                    <p>Your existing portal account has been linked to a new customer profile at <strong>{customer.company.name}</strong>.</p>
                    <div style="background-color: #f3f4f6; padding: 20px; border-radius: 8px; margin: 24px 0;">
                        <p style="margin: 0 0 8px; color: #1f2937;"><strong>Email:</strong> {existing_user.email}</p>
                        <p style="margin: 0; color: #1f2937;"><strong>Password:</strong> (Your existing password)</p>
                    </div>
                """
                msg = build_premium_email(
                    subject=f"Portal Access Updated - {customer.company.name}",
                    heading="Portal Access Updated",
                    body_text=text_content,
                    body_html=html_msg,
                    pre_header="ACCOUNT UPDATE",
                    action_url=portal_url,
                    action_text="Log In to Portal",
                    to_email=customer.email
                )
                msg.send(fail_silently=False)
            except Exception as e:
                print(f"Failed to send portal update email: {e}")

            return Response({
                "status": "success",
                "message": "Existing user account linked.",
                "credentials": {
                    "email": existing_user.email,
                    "password": "(Your existing password)"
                }
            })
            
        try:
            password = ''.join(random.choices(string.ascii_letters + string.digits, k=12))
            
            user = User.objects.create_user(
                username=customer.email,
                email=customer.email,
                password=password,
                first_name=customer.name.split(" ")[0],
                last_name=" ".join(customer.name.split(" ")[1:]),
                company=customer.company,
                role=User.Role.CUSTOMER,
            )
            
            customer.user = user
            customer.save(update_fields=["user"])

            # Send email to the customer with their credentials
            try:
                from accounts.emails import build_premium_email
                from django.conf import settings
                
                portal_url = "https://lumeo.estgrp.in/login"
                text_content = (
                    f"Hello {customer.name},\n\n"
                    f"A client portal account has been created for you at {customer.company.name}.\n\n"
                    f"You can log in at: {portal_url}\n"
                    f"Email: {user.email}\n"
                    f"Password: {password}\n\n"
                    f"Please change your password after your first login.\n\n"
                    f"Best regards,\n{customer.company.name}"
                )
                
                html_msg = f"""
                    <p>Hello <strong>{customer.name}</strong>,</p>
                    <p>A client portal account has been created for you at <strong>{customer.company.name}</strong>.</p>
                    <div style="background-color: #f3f4f6; padding: 20px; border-radius: 8px; margin: 24px 0;">
                        <p style="margin: 0 0 8px; color: #1f2937;"><strong>Email:</strong> {user.email}</p>
                        <p style="margin: 0; color: #1f2937;"><strong>Password:</strong> {password}</p>
                    </div>
                    <p style="color: #ef4444; font-size: 14px;">Please change your password after your first login.</p>
                """
                msg = build_premium_email(
                    subject=f"Your Client Portal Access - {customer.company.name}",
                    heading="Welcome to the Portal",
                    body_text=text_content,
                    body_html=html_msg,
                    pre_header="ACCOUNT CREATED",
                    action_url=portal_url,
                    action_text="Log In to Portal",
                    to_email=customer.email
                )
                msg.send(fail_silently=False)
            except Exception as e:
                # We don't want to fail the whole process if email sending fails
                print(f"Failed to send portal invite email: {e}")

            return Response({
                "status": "success",
                "message": "Portal account created.",
                "credentials": {
                    "email": user.email,
                    "password": password
                }
            })
        except Exception as e:
            import traceback
            traceback.print_exc()
            return Response({"error": f"Failed to create user: {str(e)}"}, status=400)

    @action(detail=True, methods=["post"], url_path="reset-portal-password")
    def reset_portal_password(self, request, pk=None):
        customer = self.get_object()
        
        if not customer.user:
            return Response({"error": "Customer does not have a portal account yet."}, status=400)
            
        import string
        import random
        
        password = ''.join(random.choices(string.ascii_letters + string.digits, k=12))
        customer.user.set_password(password)
        customer.user.save(update_fields=["password"])
        
        try:
            from accounts.emails import build_premium_email
            from django.conf import settings
            
            portal_url = "https://lumeo.estgrp.in/login"
            text_content = (
                f"Hello {customer.name},\n\n"
                f"Your client portal password at {customer.company.name} has been reset.\n\n"
                f"You can log in at: {portal_url}\n"
                f"Email: {customer.user.email}\n"
                f"New Password: {password}\n\n"
                f"Please change your password after logging in.\n\n"
                f"Best regards,\n{customer.company.name}"
            )
            
            html_msg = f"""
                <p>Hello <strong>{customer.name}</strong>,</p>
                <p>Your client portal password at <strong>{customer.company.name}</strong> has been reset.</p>
                <div style="background-color: #f3f4f6; padding: 20px; border-radius: 8px; margin: 24px 0;">
                    <p style="margin: 0 0 8px; color: #1f2937;"><strong>Email:</strong> {customer.user.email}</p>
                    <p style="margin: 0; color: #1f2937;"><strong>New Password:</strong> {password}</p>
                </div>
                <p style="color: #ef4444; font-size: 14px;">Please change your password after logging in.</p>
            """
            msg = build_premium_email(
                subject=f"Portal Password Reset - {customer.company.name}",
                heading="Password Reset",
                body_text=text_content,
                body_html=html_msg,
                pre_header="SECURITY",
                action_url=portal_url,
                action_text="Log In to Portal",
                to_email=customer.user.email
            )
            msg.send(fail_silently=False)
        except Exception as e:
            print(f"Failed to send portal reset email: {e}")
        
        return Response({
            "status": "success",
            "message": "Portal password reset successfully.",
            "credentials": {
                "email": customer.user.email,
                "password": password
            }
        })



class DealViewSet(CompanyScopedModelViewSet):
    serializer_class = DealSerializer
    queryset = Deal.objects.select_related("company", "assigned_to")
    search_fields = ("title",)
    ordering_fields = ("created_at", "updated_at", "title", "amount", "stage", "row_order")
    ordering = ("row_order", "-created_at")

    def apply_business_filters(self, queryset):
        stage = self.request.query_params.get("stage")
        if stage:
            queryset = queryset.filter(stage=stage)

        return self._filter_by_decimal_range(queryset, "amount")

    def perform_update(self, serializer):
        instance = serializer.save()
        # Sync the lead status for any linked leads
        for lead in instance.leads.all():
            if lead.status != instance.stage:
                lead.status = instance.stage
                lead.save(update_fields=["status"])

    @action(detail=False, methods=["post"], url_path="reorder")
    def reorder(self, request):
        from django.db import transaction
        deals_data = request.data.get("deals", [])
        if not deals_data:
            return Response({"error": "No data provided"}, status=400)

        deal_ids = [item["id"] for item in deals_data if "id" in item]

        # Verify ownership inside multi-tenant company bounds
        company_deals = Deal.objects.filter(id__in=deal_ids, company=request.user.company)
        deal_map = {deal.id: deal for deal in company_deals}

        allowed_stages = list(Deal.Stage.values)
        if hasattr(request.user.company, 'deal_pipelines') and request.user.company.deal_pipelines:
            allowed_stages.extend([p.get('name', '').lower() for p in request.user.company.deal_pipelines if isinstance(p, dict)])

        with transaction.atomic():
            for item in deals_data:
                deal_id = item.get("id")
                new_stage = item.get("stage")
                new_order = item.get("row_order")

                if deal_id not in deal_map:
                    continue
                if new_stage not in allowed_stages:
                    continue
                if not isinstance(new_order, int):
                    continue

                deal = deal_map[deal_id]
                old_stage = deal.stage
                deal.stage = new_stage
                deal.row_order = new_order
                deal.save(update_fields=["stage", "row_order"])

                if old_stage != new_stage:
                    for lead in deal.leads.all():
                        if lead.status != new_stage:
                            lead.status = new_stage
                            lead.save(update_fields=["status"])

        return Response({"status": "reordering applied successfully"})


class ProjectViewSet(CompanyScopedModelViewSet):
    permission_module = "Projects"
    serializer_class = ProjectSerializer
    queryset = Project.objects.select_related("company", "customer", "deal").prefetch_related("members")
    search_fields = ("name", "category", "status")
    ordering_fields = ("created_at", "updated_at", "name", "start_date", "deadline", "status", "progress")
    ordering = ("-created_at",)

    def apply_business_filters(self, queryset):
        user = self.request.user
        status_value = self.request.query_params.get("status")
        if status_value:
            queryset = queryset.filter(status=status_value)
            
        category_value = self.request.query_params.get("category")
        if category_value:
            queryset = queryset.filter(category=category_value)

        # Apply basic "Owned" permissions if they only have "Owned" view access
        if not user.has_management_access and user.role not in ["owner", "admin", "manager"]:
            company = getattr(user, "company", None)
            if company:
                roles = company.roles
                role_id = str(user.role).lower()
                role_def = next((r for r in roles if r.get("id") == role_id), None)
                if role_def:
                    permissions = role_def.get("permissions", {})
                    project_perms = permissions.get("Projects", {})
                    view_perm = project_perms.get("View", "None")
                    
                    if view_perm == "Owned":
                        queryset = queryset.filter(members=user)
                    elif view_perm == "None":
                        queryset = queryset.none()
        
        return queryset

class TaskViewSet(CompanyScopedModelViewSet):
    permission_module = "Tasks"
    serializer_class = TaskSerializer
    queryset = Task.objects.select_related("company", "assigned_to")
    search_fields = ("title", "assigned_to__username")
    ordering_fields = ("created_at", "updated_at", "title", "due_date", "status")
    ordering = ("-created_at",)

    def apply_business_filters(self, queryset):
        user = self.request.user
        status_value = self.request.query_params.get("status")
        if status_value:
            queryset = queryset.filter(status=status_value)

        queryset = self._filter_by_assignee(queryset)
        
        # For staff (non-management) employees with 'Owned' permission, restrict to their tasks
        if not user.has_management_access and user.role not in ["owner", "admin", "manager"]:
            company = getattr(user, "company", None)
            is_owned_only = True # Default to least privilege
            if company:
                roles = company.roles
                role_id = str(user.role).lower()
                
                # Fallback for legacy staff
                if role_id == "staff":
                    role_id = "employee"
                    
                role_data = next((r for r in roles if r.get("id") == role_id), None)
                if role_data:
                    perms = role_data.get("permissions", {})
                    task_perm = perms.get("Tasks", {})
                    if task_perm.get("View") == "All":
                        is_owned_only = False
                        
            if is_owned_only:
                queryset = queryset.filter(assigned_to=user)

        return self._filter_by_date_range(queryset, "due_date")


class NoteViewSet(CompanyScopedModelViewSet):
    permission_module = "notes"
    serializer_class = NoteSerializer
    queryset = Note.objects.select_related("company")
    search_fields = ("content",)
    ordering_fields = ("created_at", "updated_at")
    ordering = ("-created_at",)


class GlobalSearchView(APIView):
    permission_classes = [CompanyRBACPermission]

    def get(self, request):
        query = request.query_params.get("q", "").strip()
        if not query:
            return Response({"leads": [], "customers": [], "deals": [], "tasks": []})

        user = request.user
        company = getattr(user, "company", None)
        
        if not company:
            return Response({"leads": [], "customers": [], "deals": [], "tasks": []})

        # Search Leads
        leads = Lead.objects.filter(company=company).filter(
            Q(name__icontains=query) | Q(email__icontains=query)
        )[:5]

        # Search Customers
        customers = Customer.objects.filter(company=company).filter(
            Q(name__icontains=query) | Q(email__icontains=query) | Q(phone__icontains=query)
        )[:5]

        # Search Deals
        deals = Deal.objects.filter(company=company).filter(
            Q(title__icontains=query)
        )[:5]

        # Search Tasks
        tasks = Task.objects.filter(company=company).filter(
            Q(title__icontains=query)
        )[:5]

        # Search Quotes
        quotes = Quote.objects.filter(company=company).filter(
            Q(title__icontains=query) | Q(quote_number__icontains=query)
        )[:5]

        # Search Invoices
        invoices = Invoice.objects.filter(company=company).filter(
            Q(invoice_number__icontains=query)
        )[:5]

        # Search Products
        products = Product.objects.filter(company=company).filter(
            Q(name__icontains=query) | Q(sku__icontains=query) | Q(description__icontains=query)
        )[:5]

        # Search Tickets
        tickets = Ticket.objects.filter(company=company).filter(
            Q(subject__icontains=query) | Q(description__icontains=query)
        )[:5]

        # Search Orders
        orders = Order.objects.filter(company=company).filter(
            Q(order_number__icontains=query) | Q(notes__icontains=query)
        )[:5]

        # Search Events
        events = Event.objects.filter(company=company).filter(
            Q(title__icontains=query) | Q(description__icontains=query)
        )[:5]

        context = {"request": request}

        return Response({
            "leads": LeadSerializer(leads, many=True, context=context).data,
            "customers": CustomerSerializer(customers, many=True, context=context).data,
            "deals": DealSerializer(deals, many=True, context=context).data,
            "tasks": TaskSerializer(tasks, many=True, context=context).data,
            "quotes": QuoteSerializer(quotes, many=True, context=context).data,
            "invoices": InvoiceSerializer(invoices, many=True, context=context).data,
            "products": ProductSerializer(products, many=True, context=context).data,
            "tickets": TicketSerializer(tickets, many=True, context=context).data,
            "orders": OrderSerializer(orders, many=True, context=context).data,
            "events": EventSerializer(events, many=True, context=context).data,
        })


class ActivityViewSet(CompanyScopedModelViewSet):
    serializer_class = ActivitySerializer
    queryset = Activity.objects.select_related("company", "created_by")
    search_fields = ("description", "activity_type")
    ordering_fields = ("created_at",)
    ordering = ("-created_at",)

    def apply_business_filters(self, queryset):
        lead_id = self.request.query_params.get("lead")
        deal_id = self.request.query_params.get("deal")
        customer_id = self.request.query_params.get("customer")
        project_id = self.request.query_params.get("project")
        
        if lead_id:
            queryset = queryset.filter(lead_id=lead_id)
        if deal_id:
            queryset = queryset.filter(deal_id=deal_id)
        if customer_id:
            queryset = queryset.filter(customer_id=customer_id)
        if project_id:
            queryset = queryset.filter(project_id=project_id)
            
        return queryset

class AttachmentViewSet(CompanyScopedModelViewSet):
    serializer_class = AttachmentSerializer
    queryset = Attachment.objects.select_related("company", "uploaded_by")
    search_fields = ("file_name",)
    ordering_fields = ("created_at", "file_name", "file_size")
    ordering = ("-created_at",)

    # M6 fix: Allowed MIME types whitelist — reject executables and scripts
    ALLOWED_MIME_TYPES = {
        "application/pdf",
        "application/msword",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/vnd.ms-excel",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/vnd.ms-powerpoint",
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "text/plain",
        "text/csv",
        "image/jpeg",
        "image/png",
        "image/gif",
        "image/webp",
        "image/svg+xml",
        "application/zip",
        "application/x-zip-compressed",
    }
    MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB

    def create(self, request, *args, **kwargs):
        file_obj = request.FILES.get("file")
        if file_obj:
            # Size check
            if file_obj.size > self.MAX_FILE_SIZE_BYTES:
                from rest_framework.response import Response
                return Response(
                    {"file": f"File too large. Maximum allowed size is 10 MB. Your file is {file_obj.size / (1024*1024):.1f} MB."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            # MIME type check
            content_type = getattr(file_obj, "content_type", "")
            if content_type not in self.ALLOWED_MIME_TYPES:
                from rest_framework.response import Response
                return Response(
                    {"file": f"File type '{content_type}' is not allowed. Please upload a document, image, or spreadsheet."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        return super().create(request, *args, **kwargs)

    def apply_business_filters(self, queryset):
        lead_id = self.request.query_params.get("lead")
        deal_id = self.request.query_params.get("deal")
        customer_id = self.request.query_params.get("customer")

        
        if lead_id:
            queryset = queryset.filter(lead_id=lead_id)
        if deal_id:
            queryset = queryset.filter(deal_id=deal_id)
        if customer_id:
            queryset = queryset.filter(customer_id=customer_id)
            
        return queryset

class ProductViewSet(CompanyScopedModelViewSet):
    serializer_class = ProductSerializer
    queryset = Product.objects.select_related("company")
    search_fields = ("name", "sku", "description")
    ordering_fields = ("name", "price", "tax_rate", "created_at", "is_active")
    ordering = ("-created_at",)

    def apply_business_filters(self, queryset):
        params = self.request.query_params

        # Filter by active status
        is_active = params.get("is_active")
        if is_active is not None:
            if is_active.lower() in ("true", "1"):
                queryset = queryset.filter(is_active=True)
            elif is_active.lower() in ("false", "0"):
                queryset = queryset.filter(is_active=False)

        # Filter by price range
        queryset = self._filter_by_decimal_range(queryset, "price")
        queryset = self._filter_by_decimal_range(queryset, "tax_rate")

        return queryset


def generate_pdf_response(instance, doc_type="Invoice"):
    from django.http import HttpResponse
    from reportlab.lib.pagesizes import letter
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image as RLImage
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib import colors
    from companies.serializers import normalize_template_id
    import base64
    import io
    import os
    import urllib.request
    from django.conf import settings as django_settings

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter, rightMargin=40, leftMargin=40, topMargin=40, bottomMargin=40)
    story = []
    styles = getSampleStyleSheet()
    
    comp = instance.company
    settings = getattr(comp, 'invoice_settings', None)
    
    def get_setting(name, mapped_name=None, default=None):
        if settings and hasattr(settings, mapped_name or name):
            return getattr(settings, mapped_name or name)
        return default

    def _load_rl_image(src, width, height):
        if not src:
            return None
        try:
            raw = str(src).strip()
            if raw.startswith("data:") and ";base64," in raw:
                b64_part = raw.split(";base64,", 1)[1]
                return RLImage(io.BytesIO(base64.b64decode(b64_part)), width=width, height=height, kind='proportional')
            if raw.startswith("/media/") and getattr(django_settings, "MEDIA_ROOT", None):
                rel = raw[len("/media/"):].lstrip("/\\")
                local_path = os.path.join(str(django_settings.MEDIA_ROOT), rel)
                if os.path.exists(local_path):
                    return RLImage(local_path, width=width, height=height, kind='proportional')
            if raw.startswith(("http://", "https://")):
                req = urllib.request.Request(raw, headers={'User-Agent': 'Mozilla/5.0'})
                img_data = io.BytesIO(urllib.request.urlopen(req, timeout=5).read())
                return RLImage(img_data, width=width, height=height, kind='proportional')
        except Exception:
            return None
        return None

    template = normalize_template_id(get_setting("invoice_template", "template_id", "template1"))
    accent_hex = (get_setting("template_accent_color", default="#2563EB") or "#2563EB").strip()
    if not accent_hex.startswith("#"):
        accent_hex = "#2563EB"
    
    # Theme colors and layout cues based on template
    if template == "template1":  # Modern Blue
        primary_color = colors.HexColor("#2563EB")
        table_header_bg = colors.HexColor("#EFF6FF")
        title_align = 0
    elif template == "template2":  # Classic Minimal
        primary_color = colors.HexColor("#1A1714")
        table_header_bg = colors.HexColor("#F9FAFB")
        title_align = 1 # Center
    elif template == "template3":  # Bold Accent
        try:
            primary_color = colors.HexColor(accent_hex)
        except Exception:
            primary_color = colors.HexColor("#EF4444")
        table_header_bg = colors.HexColor("#FEF2F2")
        title_align = 2 # Right
    elif template == "template4":  # Edge Sidebar (Dark header)
        primary_color = colors.HexColor("#1F2937")
        table_header_bg = colors.HexColor("#F3F4F6")
        title_align = 0
    else:  # template5: Clean Corporate
        primary_color = colors.HexColor("#0F172A")
        table_header_bg = colors.HexColor("#E2E8F0")
        title_align = 0

    title_font = 'Times-Bold' if template == "template2" else 'Helvetica-Bold'
    title_style = ParagraphStyle(
        'DocTitle', parent=styles['Heading1'], fontName=title_font, fontSize=16, leading=20, textColor=primary_color, alignment=title_align
    )
    
    meta_label_style = ParagraphStyle(
        'MetaLabel', parent=styles['Normal'], fontSize=8, leading=12, textColor=colors.HexColor("#9CA3AF")
    )
    meta_value_style = ParagraphStyle(
        'MetaVal', parent=styles['Normal'], fontSize=10, leading=14, textColor=colors.HexColor("#111827")
    )
    bold_style = ParagraphStyle('BoldText', parent=styles['Normal'], fontName='Helvetica-Bold', fontSize=10, leading=14)
    
    # Header Section
    doc_number = next((getattr(instance, f) for f in ('bill_number', 'po_number', 'quote_number', 'invoice_number', 'order_number') if getattr(instance, f, None)), '')
    if not doc_number and doc_type == "Invoice":
        inv_prefix = (get_setting("invoice_prefix", default="INV") or "INV").strip()
        inv_sep = get_setting("invoice_separator", default="-")
        if inv_sep is None:
            inv_sep = "-"
        inv_digits = int(get_setting("invoice_digits", default=5) or 5)
        if inv_sep and inv_prefix.endswith(inv_sep):
            inv_prefix = inv_prefix[:-len(inv_sep)]
        doc_number = f"{inv_prefix}{inv_sep}{str(getattr(instance, 'id', 1)).zfill(inv_digits)}"
    
    left_p = _load_rl_image(get_setting("invoice_logo"), width=140, height=50)
    if not left_p:
        left_p = Paragraph(f"<b>{comp.name}</b>", title_style)
    
    from xml.sax.saxutils import escape as _esc
    sales_regime = getattr(instance, 'tax_regime', '') if doc_type in ("Invoice", "Quote") else ''
    sales_taxed = bool(sales_regime in ("in_gst", "ae_vat") and ((getattr(instance, 'tax_amount', 0) or 0) > 0 or getattr(instance, 'reverse_charge', False)))
    title_text = "TAX INVOICE" if (doc_type == "Invoice" and sales_taxed) else doc_type.upper()
    meta_info = f"<font size=16 color='#111827'><b>{title_text}</b></font><br/>"
    meta_info += f"<font size=10 color='#6B7280'>{_esc(str(doc_number))}</font><br/><br/>"

    if get_setting("show_status_on_invoice", default=True) and getattr(instance, 'status', None):
        meta_info += f"<font size=9 color='#6B7280'>Status:</font> <font size=9 color='#111827'><b>{str(instance.status).upper()}</b></font><br/>"
    
    if get_setting("show_project_on_invoice", default=True) and getattr(instance, 'deal', None):
        meta_info += f"<font size=9 color='#6B7280'>Project/Deal:</font> <font size=9 color='#111827'>{_esc(instance.deal.title)}</font><br/>"
    
    # Add title for Quote
    if doc_type == "Quote" and getattr(instance, 'title', None):
        meta_info += f"<font size=10 color='#111827'><b>{instance.title}</b></font><br/>"
        
    # Add Dates
    if doc_type == "Invoice":
        issue_date = getattr(instance, 'issue_date', None)
        due_date = getattr(instance, 'due_date', None)
        if issue_date: meta_info += f"<font size=9 color='#6B7280'>Issue Date:</font> <font size=9 color='#111827'>{issue_date}</font><br/>"
        if due_date:
            meta_info += f"<font size=9 color='#6B7280'>Due Date:</font> <font size=9 color='#111827'>{due_date}</font><br/>"
        else:
            import re as _re
            _timing_blob = " ".join([
                getattr(instance, 'terms', None) or "",
                getattr(instance, 'notes', None) or "",
                *[getattr(i, 'description', None) or "" for i in instance.items.all()],
            ])
            if _re.search(r"\bon\s+completion\b", _timing_blob, _re.IGNORECASE):
                meta_info += "<font size=9 color='#6B7280'>Payment Timing:</font> <font size=9 color='#111827'>On completion</font><br/>"
    elif doc_type == "Bill":
        issue_date = getattr(instance, 'bill_date', None)
        due_date = getattr(instance, 'due_date', None)
        if issue_date: meta_info += f"<font size=9 color='#6B7280'>Bill Date:</font> <font size=9 color='#111827'>{issue_date}</font><br/>"
        if due_date: meta_info += f"<font size=9 color='#6B7280'>Due Date:</font> <font size=9 color='#111827'>{due_date}</font><br/>"
        if getattr(instance, 'payment_terms', None):
            meta_info += f"<font size=9 color='#6B7280'>Terms:</font> <font size=9 color='#111827'>{instance.payment_terms}</font><br/>"
        if getattr(instance, 'category', None):
            category_label = getattr(instance, 'get_category_display', lambda: instance.category)()
            meta_info += f"<font size=9 color='#6B7280'>Category:</font> <font size=9 color='#111827'>{category_label}</font><br/>"
        from xml.sax.saxutils import escape as _xml_escape
        if getattr(instance, 'vendor_reference', None):
            meta_info += f"<font size=9 color='#6B7280'>Vendor Invoice #:</font> <font size=9 color='#111827'>{_xml_escape(instance.vendor_reference)}</font><br/>"
        if getattr(instance, 'reverse_charge', False):
            meta_info += "<font size=9 color='#B45309'><b>REVERSE CHARGE APPLIES</b></font><br/>"
        if getattr(instance, 'place_of_supply', None) and getattr(instance, 'tax_regime', '') == "in_gst":
            meta_info += f"<font size=9 color='#6B7280'>Place of Supply:</font> <font size=9 color='#111827'>{_xml_escape(instance.place_of_supply)}</font><br/>"
        if getattr(instance, 'purchase_order', None):
            meta_info += f"<font size=9 color='#6B7280'>PO Ref:</font> <font size=9 color='#111827'>{_xml_escape(instance.purchase_order.po_number)}</font><br/>"
    if doc_type in ("Invoice", "Quote"):
        if sales_regime == "in_gst" and getattr(instance, 'place_of_supply', ''):
            meta_info += f"<font size=9 color='#6B7280'>Place of Supply:</font> <font size=9 color='#111827'>{_esc(instance.place_of_supply)}</font><br/>"
        if getattr(instance, 'reverse_charge', False):
            meta_info += "<font size=9 color='#B45309'><b>REVERSE CHARGE APPLIES</b></font><br/>"

    if doc_type == "Purchase Order":
        issue_date = getattr(instance, 'issue_date', None)
        expected_delivery = getattr(instance, 'expected_delivery_date', None)
        if issue_date: meta_info += f"<font size=9 color='#6B7280'>Issue Date:</font> <font size=9 color='#111827'>{issue_date}</font><br/>"
        if expected_delivery: meta_info += f"<font size=9 color='#6B7280'>Expected Delivery:</font> <font size=9 color='#111827'>{expected_delivery}</font><br/>"
    elif doc_type not in ("Invoice", "Bill"):
        created_at = getattr(instance, 'created_at', None)
        valid_until = getattr(instance, 'valid_until', None)
        if created_at: meta_info += f"<font size=9 color='#6B7280'>Date:</font> <font size=9 color='#111827'>{created_at.strftime('%Y-%m-%d')}</font><br/>"
        if valid_until: meta_info += f"<font size=9 color='#6B7280'>Valid Until:</font> <font size=9 color='#111827'>{valid_until}</font><br/>"
        
    right_p_style = ParagraphStyle('RightHeader', alignment=2)
    right_p = Paragraph(meta_info, right_p_style)
    
    header_table = Table([[left_p, right_p]], colWidths=[250, 250])
    header_table.setStyle(TableStyle([
        ('VALIGN', (0,0), (-1,-1), 'TOP'), 
        ('BOTTOMPADDING', (0,0), (-1,-1), 15),
        ('LINEBELOW', (0,0), (-1,-1), 0.5, colors.HexColor("#E5E7EB"))
    ]))
    story.append(header_table)
    story.append(Spacer(1, 20))
    
    # Billing Info
    cust_name = ""
    cust_company = ""
    cust_email = ""
    cust_phone = ""
    cust_address = ""
    
    customer_obj = getattr(instance, 'customer', None)
    if not customer_obj and getattr(instance, 'deal', None):
        customer_obj = getattr(instance.deal, 'customer', getattr(instance.deal, 'lead', None))
    
    if doc_type in ["Purchase Order", "Bill"]:
        vendor_obj = getattr(instance, 'vendor', None)
        if vendor_obj:
            cust_name = f"<b>{getattr(vendor_obj, 'name', '')}</b><br/>"
            if getattr(vendor_obj, 'email', None): cust_email = f"{vendor_obj.email}<br/>"
            if getattr(vendor_obj, 'phone', None): cust_phone = f"{vendor_obj.phone}<br/>"
            if getattr(vendor_obj, 'address', None): cust_address = f"{vendor_obj.address}<br/>"
            vendor_tax_id = getattr(instance, 'vendor_tax_id', None)
            if vendor_tax_id:
                tax_id_label = {"in_gst": "GSTIN", "ae_vat": "TRN"}.get(getattr(instance, 'tax_regime', ''), "Tax ID")
                cust_address += f"{tax_id_label}: {vendor_tax_id}<br/>"
        else:
            cust_name = "<b>Vendor Record</b>"
    else:
        if customer_obj:
            from .utils_pdf import safe_client_company_name

            cust_custom_data = getattr(customer_obj, 'custom_data', None) or {}
            if get_setting("show_client_name", default=True):
                cust_name = f"<b>{_esc(getattr(customer_obj, 'name', '') or '')}</b><br/>"
            if get_setting("show_client_company_name", default=True):
                client_co = safe_client_company_name(customer_obj, comp, settings)
                if client_co:
                    cust_company = f"{_esc(client_co)}<br/>"
            if get_setting("show_client_email", default=True) and getattr(customer_obj, 'email', None):
                cust_email = f"{_esc(str(customer_obj.email))}<br/>"
            if get_setting("show_client_phone", default=True) and getattr(customer_obj, 'phone', None):
                cust_phone = f"{_esc(str(customer_obj.phone))}<br/>"
            if get_setting("show_client_address", default=True) and cust_custom_data.get('address'):
                cust_address = f"{_esc(str(cust_custom_data.get('address')))}<br/>"
            client_tax_id = (getattr(instance, 'customer_tax_id', '') or getattr(customer_obj, 'tax_id', '') or '').strip()
            if client_tax_id and get_setting("show_receiver_tax_number", default=False):
                client_tax_label = {"in_gst": "GSTIN", "ae_vat": "TRN"}.get(sales_regime, "Tax ID")
                cust_address += f"{client_tax_label}: {_esc(client_tax_id)}<br/>"
        else:
            cust_name = "<b>Customer Record</b>"
        
    recipient_text = f"{cust_name}{cust_company}{cust_email}{cust_phone}{cust_address}"
        
    from .currency import pdf_symbol
    doc_currency = (getattr(instance, 'currency', None) or comp.currency or "USD").upper()
    curr = pdf_symbol(doc_currency)
    
    sender_text = f"<b>{comp.name}</b>"
    address_parts = [p for p in [comp.address_line1, comp.address_line2, comp.city, comp.state, comp.postal_code, comp.country] if p]
    if address_parts:
        sender_text += f"<br/>{', '.join(address_parts)}"

    _placeholder_ids = {"27aaaaa0000a1z5", "aaa-0000-llp", "gb123456789", "01234567"}
    comp_tax = (get_setting("company_tax_id", default="") or comp.tax_id or "").strip()
    if comp_tax and comp_tax.lower() not in _placeholder_ids and get_setting("show_sender_tax_number", default=False):
        sender_label = comp.tax_id_label or {"in_gst": "GSTIN", "ae_vat": "TRN"}.get(sales_regime, "Tax ID")
        sender_text += f"<br/>{_esc(sender_label)}: {_esc(comp_tax)}"
    comp_reg = (get_setting("company_registration_number", default="") or "").strip()
    if comp_reg and comp_reg.lower() not in _placeholder_ids:
        sender_text += f"<br/>Reg No: {_esc(comp_reg)}"
        
    if doc_type == "Bill":
        from_label = "BILL FROM (VENDOR)"
        to_label = "BILLED TO (COMPANY)"
        billing_data = [
            [Paragraph(f"<b>{from_label}</b>", meta_label_style), Paragraph(f"<b>{to_label}</b>", meta_label_style)],
            [Paragraph(recipient_text, meta_value_style), Paragraph(sender_text, meta_value_style)]
        ]
    else:
        from_label = "BILLED FROM" if doc_type == "Invoice" else "PREPARED BY"
        if doc_type == "Invoice":
            to_label = "BILLED TO"
        elif doc_type == "Purchase Order":
            to_label = "VENDOR"
        else:
            to_label = "PREPARED FOR"
        
        billing_data = [
            [Paragraph(f"<b>{from_label}</b>", meta_label_style), Paragraph(f"<b>{to_label}</b>", meta_label_style)],
            [Paragraph(sender_text, meta_value_style), Paragraph(recipient_text, meta_value_style)]
        ]
    
    billing_table = Table(billing_data, colWidths=[250, 250])
    billing_table.setStyle(TableStyle([
        ('VALIGN', (0,0), (-1,-1), 'TOP'), 
        ('BOTTOMPADDING', (0,0), (-1,-1), 5),
    ]))
    story.append(billing_table)
    story.append(Spacer(1, 30))
    
    # Items Table
    left_normal = ParagraphStyle('LeftNormal', parent=styles['Normal'], alignment=0)
    left_label = ParagraphStyle('LeftLabel', parent=meta_label_style, alignment=0, fontName='Helvetica-Bold')
    
    show_hsn = bool(get_setting("show_hsn_sac_code", default=False))
    
    header_row = [Paragraph("<b>Item & Description</b>", left_label)]
    if show_hsn:
        header_row.append(Paragraph("<b>HSN/SAC</b>", left_label))
    header_row.extend([
        Paragraph("<b>Qty</b>", left_label),
        Paragraph("<b>Rate</b>", left_label),
        Paragraph("<b>Amount</b>", left_label)
    ])
    
    table_data = [header_row]
    
    for item in instance.items.all():
        hsn = getattr(item, "hsn_sac_code", "") or "-"
        item_name = getattr(item, 'name', None)
        item_desc = item.description or ""
        
        if item_name:
            item_html = f"{item_name}<br/><font color='#666666'>{item_desc}</font>"
        else:
            item_html = item_desc
            
        row = [Paragraph(item_html, styles['Normal'])]
        if show_hsn:
            row.append(Paragraph(hsn, left_normal))
        # Calculate line item amount explicitly (tax exclusive)
        line_amount = (item.quantity or 0) * (item.unit_price or 0)
        row.extend([
            Paragraph(str(item.quantity), left_normal),
            Paragraph(f"{curr}{item.unit_price:,.2f}", left_normal),
            Paragraph(f"{curr}{line_amount:,.2f}", left_normal)
        ])
        table_data.append(row)
    
    col_widths = [200, 60, 50, 90, 100] if show_hsn else [240, 50, 100, 110]
    items_table = Table(table_data, colWidths=col_widths)
    ts = [
        ('VALIGN', (0,0), (-1,-1), 'TOP'),
        ('BACKGROUND', (0,0), (-1,0), table_header_bg),
        ('BOTTOMPADDING', (0,0), (-1,0), 10),
        ('TOPPADDING', (0,0), (-1,0), 10),
        ('BOTTOMPADDING', (0,1), (-1,-1), 12),
        ('TOPPADDING', (0,1), (-1,-1), 12),
        ('LINEABOVE', (0,0), (-1,0), 0.75, primary_color),
        ('LINEBELOW', (0,0), (-1,0), 0.75, primary_color),
    ]
    if template == "template5":
        ts.append(('GRID', (0,0), (-1,-1), 0.35, colors.HexColor("#CBD5E1")))
    items_table.setStyle(TableStyle(ts))
    story.append(items_table)
    story.append(Spacer(1, 20))
    
    # Totals Section
    right_normal = ParagraphStyle('RightNormal', parent=styles['Normal'], alignment=2)
    right_total = ParagraphStyle('RightTotal', parent=bold_style, alignment=2, textColor=primary_color, fontSize=11)
    
    totals_data = [
        [Paragraph("Subtotal:", right_normal), Paragraph(f"{curr}{instance.subtotal:,.2f}", right_normal)],
        [Paragraph("Tax:", right_normal), Paragraph(f"{curr}{instance.tax_amount:,.2f}", right_normal)],
        [Paragraph("<b>Total:</b>", right_total), Paragraph(f"<b>{curr}{getattr(instance, 'total_amount', getattr(instance, 'total', 0)):,.2f}</b>", right_total)]
    ]

    if doc_type == "Bill":
        def _row(label, value, style=right_normal):
            return [Paragraph(label, style), Paragraph(f"{curr}{value:,.2f}", style)]

        totals_data = [_row("Subtotal:", instance.subtotal)]
        if instance.discount_amount:
            totals_data.append(_row("Discount:", -instance.discount_amount))
            totals_data.append(_row("Taxable Value:", instance.taxable_amount))
        tax_name = {"in_gst": "GST", "ae_vat": "VAT"}.get(instance.tax_regime, "Tax")
        if instance.igst_amount:
            totals_data.append(_row("IGST:", instance.igst_amount))
        elif instance.cgst_amount or instance.sgst_amount:
            totals_data.append(_row("CGST:", instance.cgst_amount))
            totals_data.append(_row("SGST:", instance.sgst_amount))
        elif instance.tax_amount:
            totals_data.append(_row(f"{tax_name}:", instance.tax_amount))
        if instance.round_off:
            totals_data.append(_row("Round Off:", instance.round_off))
        totals_data.append([Paragraph("<b>Invoice Total:</b>", right_total), Paragraph(f"<b>{curr}{instance.total_amount:,.2f}</b>", right_total)])
        if instance.tds_amount:
            section = instance.get_tds_section_display().split(" - ")[0] if instance.tds_section else ""
            totals_data.append(_row(f"Less TDS {section} @ {instance.tds_rate:g}%:", -instance.tds_amount))
            totals_data.append([Paragraph("<b>Net Payable:</b>", right_total), Paragraph(f"<b>{curr}{instance.net_payable:,.2f}</b>", right_total)])
        if instance.reverse_charge:
            muted = ParagraphStyle('RightMuted', parent=right_normal, textColor=colors.HexColor("#6B7280"), fontSize=8)
            totals_data.append([
                Paragraph(f"{tax_name} payable under reverse charge (self-accounted, not payable to vendor):", muted),
                Paragraph(f"{curr}{instance.reverse_charge_amount:,.2f}", muted),
            ])

    if doc_type in ("Invoice", "Quote") and hasattr(instance, "cgst_amount"):
        def _srow(label, value, style=right_normal):
            return [Paragraph(label, style), Paragraph(f"{curr}{value:,.2f}", style)]

        tax_name = {"in_gst": "GST", "ae_vat": "VAT"}.get(sales_regime, "Tax")
        rates = sorted({float(i.tax_rate or 0) for i in instance.items.all() if (i.tax_rate or 0) > 0 and getattr(i, "tax_category", "") not in ("zero", "exempt")})
        rate_suffix = f" @ {rates[0]:g}%" if len(rates) == 1 else ""
        half_suffix = f" @ {rates[0] / 2:g}%" if len(rates) == 1 else ""
        totals_data = [_srow("Subtotal:", instance.subtotal)]
        disc_amt = getattr(instance, "discount_amount", 0) or 0
        if disc_amt > 0:
            d_type = getattr(instance, "discount_type", "flat") or "flat"
            d_val = getattr(instance, "discount_value", 0) or 0
            disc_lbl = f"Discount ({float(d_val):g}%):" if d_type == "percent" and d_val else "Discount:"
            totals_data.append(_srow(disc_lbl, -disc_amt))
            if getattr(instance, "tax_amount", 0) or 0:
                totals_data.append(_srow("Taxable Value:", instance.subtotal - disc_amt))
        if instance.igst_amount:
            totals_data.append(_srow(f"IGST{rate_suffix}:", instance.igst_amount))
        elif instance.cgst_amount or instance.sgst_amount:
            totals_data.append(_srow(f"CGST{half_suffix}:", instance.cgst_amount))
            totals_data.append(_srow(f"SGST{half_suffix}:", instance.sgst_amount))
        elif instance.tax_amount:
            totals_data.append(_srow(f"{tax_name}{rate_suffix}:", instance.tax_amount))
        elif not instance.reverse_charge:
            cats = {getattr(i, "tax_category", "") for i in instance.items.all() if getattr(i, "tax_category", "")}
            if cats == {"exempt"}:
                totals_data.append(_srow(f"{tax_name} (Exempt):", 0))
            elif cats == {"zero"}:
                zero_label = "Nil-rated" if sales_regime == "in_gst" else "0% Zero-rated"
                totals_data.append(_srow(f"{tax_name} ({zero_label}):", 0))
            else:
                totals_data.append(_srow(f"{tax_name} (Not Charged):", 0))
        totals_data.append([Paragraph("<b>Total:</b>", right_total), Paragraph(f"<b>{curr}{instance.total:,.2f}</b>", right_total)])
        if instance.reverse_charge:
            muted = ParagraphStyle('RightMutedRC', parent=right_normal, textColor=colors.HexColor("#6B7280"), fontSize=8)
            totals_data.append([
                Paragraph(f"{tax_name} payable by the recipient under reverse charge:", muted),
                Paragraph(f"{curr}{instance.reverse_charge_amount:,.2f}", muted),
            ])

    invoice_pending_val = None
    if doc_type in ["Invoice", "Receipt", "Bill"] and hasattr(instance, "amount_paid"):
        paid_style = ParagraphStyle('RightPaid', parent=right_normal, textColor=colors.HexColor("#059669"))
        due_style = ParagraphStyle('RightDue', parent=right_total, textColor=colors.HexColor("#DC2626"))
        total_val = getattr(instance, 'total_amount', getattr(instance, 'total', 0)) or 0
        paid_val = instance.amount_paid or 0
        due_val = instance.amount_due if instance.amount_due is not None else total_val

        if doc_type == "Invoice":
            if getattr(instance, "status", None) == "paid" and paid_val <= 0:
                paid_val = total_val
                due_val = 0
            elif getattr(instance, "status", None) == "void":
                due_val = 0
            invoice_pending_val = max(due_val, 0)
            totals_data.extend([
                [Paragraph("Received:", right_normal), Paragraph(f"{curr}{paid_val:,.2f}", paid_style)],
                [Paragraph("<b>Pending:</b>", right_total), Paragraph(f"<b>{curr}{invoice_pending_val:,.2f}</b>", due_style)]
            ])
        else:
            totals_data.extend([
                [Paragraph("Amount Paid:", right_normal), Paragraph(f"{curr}{paid_val:,.2f}", paid_style)],
                [Paragraph("<b>Balance Due:</b>", right_total), Paragraph(f"<b>{curr}{due_val:,.2f}</b>", due_style)]
            ])
    totals_table = Table(totals_data, colWidths=[380, 120])
    totals_table.setStyle(TableStyle([
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('BOTTOMPADDING', (0,0), (-1,-1), 6),
        ('TOPPADDING', (0,0), (-1,-1), 6),
    ]))
    story.append(totals_table)
    story.append(Spacer(1, 40))

    # Payment QR (Finance settings): uploaded scanner image or a UPI QR with the amount due
    if doc_type in ("Invoice", "Quote"):
        from decimal import Decimal as _D
        from .payment_qr import payment_qr_flowable
        qr_raw = invoice_pending_val if (doc_type == "Invoice" and invoice_pending_val is not None) else (instance.amount_due if doc_type == "Invoice" else instance.total or 0)
        qr_amount = _D(str(qr_raw))
        if qr_amount > 0:
            qr_flow, qr_caption = payment_qr_flowable(comp, doc_type.lower(), doc_currency, qr_amount, 90, note=str(doc_number))
            if qr_flow is not None:
                qr_text = Paragraph(
                    f"<b>{_esc(qr_caption)}</b><br/><font size=9 color='#6B7280'>Amount: {curr}{qr_amount:,.2f} &nbsp;·&nbsp; Ref: {_esc(str(doc_number))}</font>",
                    meta_value_style,
                )
                qr_table = Table([[qr_flow, qr_text]], colWidths=[105, 395])
                qr_table.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'MIDDLE')]))
                story.append(qr_table)
                story.append(Spacer(1, 24))
    
    # Terms & Signature
    terms_p = []
    
    if doc_type == "Purchase Order":
        instance_terms = getattr(instance, 'terms_conditions', None)
        terms_text = instance_terms if instance_terms else get_setting("purchase_order_terms", default="Standard purchase order terms apply.")
        terms_label = "Purchase Order Terms"
    elif doc_type == "Bill":
        instance_terms = getattr(instance, 'notes', None)
        terms_text = instance_terms if instance_terms else "Standard Accounts Payable Voucher."
        terms_label = "Bill Notes & Payment Instructions"
    elif doc_type == "Invoice":
        instance_terms = (getattr(instance, 'terms', None) or "").strip()
        terms_text = instance_terms if instance_terms else get_setting("invoice_terms", default="Thank you for your business.")
        terms_label = "Terms & Conditions"
    else:
        terms_text = get_setting("invoice_terms", default="Thank you for your business.")
        terms_label = "Quote Terms & Conditions"
        
    notes_style = ParagraphStyle('Notes', parent=styles['Normal'], fontSize=10, textColor=colors.HexColor("#6B7280"), fontName='Helvetica-Oblique')
    info_val_style = ParagraphStyle('InfoVal', parent=styles['Normal'], fontSize=9, textColor=colors.HexColor("#4B5563"), leading=13)
    
    if terms_text:
        clean_terms = terms_text.strip().lower()
        if clean_terms in ["thank you for your business.", "thank you for your business", "thanks for your business!", "standard purchase order terms apply.", "standard purchase order terms apply"]:
            terms_p.append(Paragraph(terms_text, notes_style))
        else:
            terms_p.append(Paragraph(f"<font color='#111827'><b>{terms_label}</b></font>", bold_style))
            terms_p.append(Spacer(1, 6))
            terms_p.append(Paragraph(_esc(terms_text).replace('\n', '<br/>'), info_val_style))

    if doc_type == "Invoice":
        inv_notes = (getattr(instance, 'notes', None) or "").strip()
        if inv_notes and inv_notes.lower() != (terms_text or "").strip().lower():
            if terms_p: terms_p.append(Spacer(1, 12))
            terms_p.append(Paragraph("<font color='#111827'><b>Service Period & Notes</b></font>", bold_style))
            terms_p.append(Spacer(1, 6))
            terms_p.append(Paragraph(_esc(inv_notes).replace('\n', '<br/>'), info_val_style))
    
    other_info = get_setting("invoice_other_information", default="")
    if other_info:
        if terms_p: terms_p.append(Spacer(1, 15))
        terms_p.append(Paragraph("<font color='#111827'><b>Other Information</b></font>", bold_style))
        terms_p.append(Spacer(1, 6))
        terms_p.append(Paragraph(_esc(other_info).replace('\n', '<br/>'), info_val_style))
        
    if get_setting("show_tax_calculation_message", default=False):
        if terms_p: terms_p.append(Spacer(1, 15))
        terms_p.append(Paragraph("<font color='#6B7280'><i>Note: Tax is calculated based on applicable local rates.</i></font>", info_val_style))

    sig_p = []
    if get_setting("show_authorised_signatory", default=False):
        sig_p.append(Spacer(1, 20))
        auth_sig = get_setting("authorised_signatory_signature")
        sig_img = _load_rl_image(auth_sig, width=120, height=40)
        if sig_img is not None:
            sig_p.append(sig_img)
        else:
            sig_p.append(Paragraph("<i>[Signature Image Placeholder]</i>", styles['Normal']))
        sig_p.append(Paragraph("<b>Authorised Signatory</b>", styles['Normal']))
        
    if terms_p or sig_p:
        footer_table = Table([[terms_p, sig_p]], colWidths=[350, 150])
        footer_table.setStyle(TableStyle([
            ('VALIGN', (0,0), (-1,-1), 'TOP')
        ]))
        story.append(footer_table)
    
    doc.build(story)
    buffer.seek(0)
    response = HttpResponse(buffer, content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{doc_type}_{doc_number}.pdf"'
    return response


class QuoteViewSet(CompanyScopedModelViewSet):
    serializer_class = QuoteSerializer
    queryset = Quote.objects.select_related("company", "deal", "lead", "customer").prefetch_related("items")
    search_fields = ("quote_number", "title", "client_name")
    ordering_fields = ("created_at", "updated_at", "status", "total")
    ordering = ("-created_at",)
    filterset_fields = ("status", "deal", "lead", "customer")

    def apply_business_filters(self, queryset):
        deal_id = self.request.query_params.get("deal")
        if deal_id:
            queryset = queryset.filter(deal_id=deal_id)
        lead_id = self.request.query_params.get("lead")
        if lead_id:
            queryset = queryset.filter(lead_id=lead_id)
        customer_id = self.request.query_params.get("customer")
        if customer_id:
            queryset = queryset.filter(customer_id=customer_id)
        return queryset

    @action(detail=False, methods=['get'], url_path='next-number')
    def next_number(self, request):
        from .numbering import next_available_document_number
        company = getattr(request.user, "company", None)
        return Response({"next_number": next_available_document_number(company, "quote")})

    @action(detail=False, methods=['get'], url_path='check-number')
    def check_number(self, request):
        raw_number = (request.query_params.get("quote_number") or "").strip()
        exclude_id = request.query_params.get("exclude_id")
        if not raw_number:
            return Response({"available": True, "quote_number": "", "detail": ""})
        qs = Quote.objects.filter(quote_number__iexact=raw_number)
        if exclude_id and str(exclude_id).isdigit():
            qs = qs.exclude(pk=int(exclude_id))
        exists = qs.exists()
        return Response({
            "available": not exists,
            "quote_number": raw_number,
            "detail": f"Quote number '{raw_number}' already exists." if exists else "",
        })

    @action(detail=True, methods=['get'])
    def pdf(self, request, pk=None):
        quote = self.get_object()
        from .utils_quote_pdf import generate_agency_quote_pdf_response
        return generate_agency_quote_pdf_response(quote)

    @action(detail=True, methods=['post'])
    def approve(self, request, pk=None):
        quote = self.get_object()
        quote.is_locked = True
        quote.status = Quote.Status.SENT
        quote.save(update_fields=['is_locked', 'status', 'updated_at'])
        return Response({'status': 'Quote approved and locked as Read-Only'})


class QuoteTemplateViewSet(CompanyScopedModelViewSet):
    serializer_class = QuoteTemplateSerializer
    queryset = QuoteTemplate.objects.all()
    search_fields = ("name", "title")
    ordering_fields = ("name", "is_default", "created_at")
    ordering = ("-is_default", "name")

    def perform_create(self, serializer):
        is_default = serializer.validated_data.get("is_default", False)
        if is_default and self.request.user.company_id:
            QuoteTemplate.objects.filter(company_id=self.request.user.company_id, is_default=True).update(is_default=False)
        super().perform_create(serializer)

    def perform_update(self, serializer):
        is_default = serializer.validated_data.get("is_default", False)
        if is_default and self.request.user.company_id:
            QuoteTemplate.objects.filter(company_id=self.request.user.company_id, is_default=True).exclude(pk=serializer.instance.pk).update(is_default=False)
        super().perform_update(serializer)


class InvoiceViewSet(CompanyScopedModelViewSet):
    serializer_class = InvoiceSerializer
    queryset = Invoice.objects.select_related("company", "deal", "customer", "company__invoice_settings").prefetch_related("items", "payments", "company__payment_methods")
    search_fields = ("invoice_number",)
    ordering_fields = ("created_at", "updated_at", "status", "issue_date", "due_date", "total")
    ordering = ("-created_at",)
    filterset_fields = ("status", "deal", "customer")

    def apply_business_filters(self, queryset):
        deal_id = self.request.query_params.get("deal")
        customer_id = self.request.query_params.get("customer")
        if deal_id:
            queryset = queryset.filter(deal_id=deal_id)
        if customer_id:
            queryset = queryset.filter(customer_id=customer_id)
        return queryset

    @action(detail=False, methods=['get'], url_path='next-number')
    def next_number(self, request):
        from .numbering import next_available_document_number
        company = getattr(request.user, "company", None)
        return Response({"next_number": next_available_document_number(company, "invoice")})

    @action(detail=False, methods=['get'], url_path='check-number')
    def check_number(self, request):
        raw_number = (request.query_params.get("invoice_number") or "").strip()
        exclude_id = request.query_params.get("exclude_id")
        if not raw_number:
            return Response({"available": True, "invoice_number": "", "detail": ""})
        qs = self.get_queryset().filter(invoice_number__iexact=raw_number)
        if exclude_id and str(exclude_id).isdigit():
            qs = qs.exclude(pk=int(exclude_id))
        exists = qs.exists()
        return Response({
            "available": not exists,
            "invoice_number": raw_number,
            "detail": f"Invoice number '{raw_number}' already exists." if exists else "",
        })

    @action(detail=True, methods=['get'])
    def pdf(self, request, pk=None):
        invoice = self.get_object()
        return generate_pdf_response(invoice, doc_type="Invoice")

    @staticmethod
    def _parse_payment_amount(raw_amount):
        if raw_amount in (None, ""):
            return None, "amount must be greater than 0"
        try:
            amt = Decimal(str(raw_amount))
        except (InvalidOperation, TypeError, ValueError):
            return None, "amount must be a valid number"
        if amt <= 0:
            return None, "amount must be greater than 0"
        return amt, None

    @staticmethod
    def _reconcile_invoice_payment_status(invoice):
        if invoice.status == Invoice.Status.VOID:
            return
        paid = sum((p.amount for p in invoice.payments.all()), Decimal("0"))
        due = (invoice.total or Decimal("0")) - paid
        if due <= 0 and (invoice.total or Decimal("0")) > 0:
            invoice.status = Invoice.Status.PAID
        elif due <= 0 and paid > 0:
            invoice.status = Invoice.Status.PAID
        elif paid > 0:
            invoice.status = Invoice.Status.PARTIALLY_PAID
        elif invoice.status in (Invoice.Status.PAID, Invoice.Status.PARTIALLY_PAID):
            if invoice.due_date and invoice.due_date < dj_timezone.localdate():
                invoice.status = Invoice.Status.OVERDUE
            else:
                invoice.status = Invoice.Status.SENT
        invoice.save(update_fields=["status", "updated_at"])

    @action(detail=True, methods=['post'])
    def add_payment(self, request, pk=None):
        invoice = self.get_object()
        amount, amt_err = self._parse_payment_amount(request.data.get('amount'))
        payment_method = (request.data.get('payment_method') or '').strip()
        transaction_id = request.data.get('transaction_id', '')
        notes = request.data.get('notes', '')
        raw_date = request.data.get('payment_date')

        if amt_err or not payment_method:
            return Response({"error": amt_err or "amount and payment_method are required"}, status=400)

        payment_date = dj_timezone.localdate()
        if raw_date not in (None, ""):
            parsed_date = parse_date(str(raw_date).strip())
            if not parsed_date:
                return Response({"error": "Invalid payment_date. Use YYYY-MM-DD."}, status=400)
            payment_date = parsed_date

        if payment_method == "Check":
            payment_method = "Cheque"

        import uuid
        receipt_number = f"REC-{uuid.uuid4().hex[:6].upper()}"

        from .models import InvoicePayment
        InvoicePayment.objects.create(
            invoice=invoice,
            amount=amount,
            payment_date=payment_date,
            payment_method=payment_method[:50],
            transaction_id=transaction_id or "",
            receipt_number=receipt_number,
            notes=notes or "",
        )

        invoice.refresh_from_db()
        self._reconcile_invoice_payment_status(invoice)
        return Response(InvoiceSerializer(invoice, context={"request": request}).data)

    @action(detail=True, methods=['patch', 'put', 'delete'], url_path=r'payments/(?P<payment_id>\d+)')
    def manage_payment(self, request, pk=None, payment_id=None):
        invoice = self.get_object()
        from .models import InvoicePayment
        payment = get_object_or_404(InvoicePayment, id=payment_id, invoice=invoice)

        if request.method == "DELETE":
            payment.delete()
            invoice.refresh_from_db()
            self._reconcile_invoice_payment_status(invoice)
            return Response(InvoiceSerializer(invoice, context={"request": request}).data)

        update_fields = []
        if "amount" in request.data:
            amt, amt_err = self._parse_payment_amount(request.data.get("amount"))
            if amt_err:
                return Response({"error": amt_err}, status=400)
            payment.amount = amt
            update_fields.append("amount")

        if "payment_date" in request.data:
            raw_date = request.data.get("payment_date")
            parsed_date = parse_date(str(raw_date or "").strip())
            if not parsed_date:
                return Response({"error": "Invalid payment_date. Use YYYY-MM-DD."}, status=400)
            payment.payment_date = parsed_date
            update_fields.append("payment_date")

        if "payment_method" in request.data:
            pm = str(request.data.get("payment_method") or "").strip()
            if not pm:
                return Response({"error": "payment_method cannot be blank"}, status=400)
            payment.payment_method = ("Cheque" if pm == "Check" else pm)[:50]
            update_fields.append("payment_method")

        if "transaction_id" in request.data:
            payment.transaction_id = str(request.data.get("transaction_id") or "")
            update_fields.append("transaction_id")

        if "notes" in request.data:
            payment.notes = str(request.data.get("notes") or "")
            update_fields.append("notes")

        if update_fields:
            payment.save(update_fields=update_fields)
            invoice.refresh_from_db()
            self._reconcile_invoice_payment_status(invoice)

        return Response(InvoiceSerializer(invoice, context={"request": request}).data)

    @action(detail=True, methods=['get'])
    def receipt_pdf(self, request, pk=None):
        payment_id = request.query_params.get('payment_id')
        if not payment_id:
            return Response({"error": "payment_id is required"}, status=400)
            
        invoice = self.get_object()
        from .models import InvoicePayment
        from django.shortcuts import get_object_or_404
        payment = get_object_or_404(InvoicePayment, id=payment_id, invoice=invoice)
        
        from .utils_pdf import generate_receipt_pdf_response
        return generate_receipt_pdf_response(payment)


class CustomFieldDefinitionViewSet(CompanyScopedModelViewSet):
    def get_permissions(self):
        if self.action in ["list", "retrieve"]:
            return [IsAuthenticated()]
        return [IsAuthenticated(), AdminOnlyRBACPermission()]
    serializer_class = CustomFieldDefinitionSerializer
    queryset = CustomFieldDefinition.objects.select_related("company")
    search_fields = ("label", "name")
    ordering_fields = ("label", "created_at")
    ordering = ("label",)

    def apply_business_filters(self, queryset):
        model_name = self.request.query_params.get("model_name")
        if model_name:
            queryset = queryset.filter(model_name=model_name)
        return queryset


class WorkflowRuleViewSet(CompanyScopedModelViewSet):
    permission_classes = [IsAuthenticated, AdminOnlyRBACPermission]
    serializer_class = WorkflowRuleSerializer
    queryset = WorkflowRule.objects.select_related("company")
    search_fields = ("name",)
    ordering_fields = ("name", "created_at")
    ordering = ("-created_at",)

    def apply_business_filters(self, queryset):
        trigger_event = self.request.query_params.get("trigger_event")
        if trigger_event:
            queryset = queryset.filter(trigger_event=trigger_event)
        return queryset


class WorkflowSequenceViewSet(CompanyScopedModelViewSet):
    permission_classes = [IsAuthenticated, AdminOnlyRBACPermission]
    serializer_class = WorkflowSequenceSerializer
    queryset = WorkflowSequence.objects.select_related("company").prefetch_related(
        "steps",
        "steps__email_template",
    )
    search_fields = ("name",)
    ordering_fields = ("name", "created_at")
    ordering = ("-created_at",)

    def apply_business_filters(self, queryset):
        trigger_event = self.request.query_params.get("trigger_event")
        if trigger_event:
            queryset = queryset.filter(trigger_event=trigger_event)
        return queryset


import hmac
import hashlib
import json
import requests

class SMTPConfigViewSet(CompanyScopedModelViewSet):
    permission_classes = [IsAuthenticated, AdminOnlyRBACPermission]
    serializer_class = SMTPConfigSerializer
    queryset = SMTPConfig.objects.select_related("company")


class EmailTemplateViewSet(CompanyScopedModelViewSet):
    permission_classes = [IsAuthenticated, AdminOnlyRBACPermission]
    serializer_class = EmailTemplateSerializer
    queryset = EmailTemplate.objects.select_related("company")
    search_fields = ("name", "subject")
    ordering = ("name",)


class WebhookSubscriptionViewSet(CompanyScopedModelViewSet):
    permission_classes = [IsAuthenticated, AdminOnlyRBACPermission]
    serializer_class = WebhookSubscriptionSerializer
    queryset = WebhookSubscription.objects.select_related("company")
    search_fields = ("target_url",)
    ordering = ("-created_at",)

    @action(detail=True, methods=["post"], url_path="test-event")
    def test_event(self, request, pk=None):
        subscription = self.get_object()
        
        from django.utils import timezone as dj_timezone
        payload = {
            "event": "webhook.test",
            "message": "This is a test event from Lumeo CRM integrations panel.",
            # H3 fix: timestamp must be an ISO datetime string, not the company name
            "timestamp": dj_timezone.now().isoformat(),
            "test": True,
        }
        
        signature = hmac.new(
            subscription.secret_token.encode("utf-8"),
            json.dumps(payload).encode("utf-8"),
            hashlib.sha256
        ).hexdigest()
        
        headers = {
            "Content-Type": "application/json",
            "X-Lumeo-Signature": signature
        }
        
        try:
            res = requests.post(subscription.target_url, json=payload, headers=headers, timeout=5)
            log = WebhookDeliveryLog.objects.create(
                subscription=subscription,
                event_type="webhook.test",
                payload=payload,
                response_status=res.status_code,
                response_body=res.text[:1000]
            )
        except Exception as e:
            log = WebhookDeliveryLog.objects.create(
                subscription=subscription,
                event_type="webhook.test",
                payload=payload,
                response_status=500,
                response_body=str(e)
            )

        serializer = WebhookDeliveryLogSerializer(log)
        return Response(serializer.data)


from rest_framework.viewsets import ReadOnlyModelViewSet

class WebhookDeliveryLogViewSet(ReadOnlyModelViewSet):
    # M9 fix: use ReadOnlyModelViewSet — logs must never be mutated via API
    serializer_class = WebhookDeliveryLogSerializer
    permission_classes = [IsAuthenticated, CompanyRBACPermission]

    def get_queryset(self):
        user = self.request.user
        if not user.is_authenticated or user.company_id is None:
            return WebhookDeliveryLog.objects.none()
        return WebhookDeliveryLog.objects.filter(subscription__company_id=user.company_id)


class TimesheetViewSet(CompanyScopedModelViewSet):
    queryset = Timesheet.objects.all()
    serializer_class = TimesheetSerializer
    filterset_fields = ["user", "project", "task", "status", "date"]
    search_fields = ["description", "user__email", "user__first_name", "user__last_name", "project__name", "task__title"]
    ordering_fields = ["date", "created_at", "hours"]


class EmailSendView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        subject = request.data.get("subject", "").strip()
        body = request.data.get("body", "").strip()
        lead_id = request.data.get("lead_id")
        customer_id = request.data.get("customer_id")
        deal_id = request.data.get("deal_id")
        project_id = request.data.get("project_id")
        to_email = request.data.get("to_email", "").strip()
        raw_use_letterhead = request.data.get("use_letterhead", None)
        use_letterhead = None if raw_use_letterhead is None else bool(raw_use_letterhead)

        if not subject:
            return Response({"error": "Subject is required."}, status=400)
        if not body:
            return Response({"error": "Email body is required."}, status=400)

        lead = None
        customer = None
        deal = None
        project = None
        if lead_id:
            lead = Lead.objects.filter(company=request.user.company, id=lead_id).first()
        elif customer_id:
            customer = Customer.objects.filter(company=request.user.company, id=customer_id).first()
        elif deal_id:
            deal = Deal.objects.filter(company=request.user.company, id=deal_id).first()
        elif project_id:
            project = Project.objects.filter(company=request.user.company, id=project_id).first()

        try:
            send_crm_email(
                company=request.user.company,
                subject_template=subject,
                body_template=body,
                lead=lead,
                customer=customer,
                deal=deal,
                project=project,
                to_email=to_email,
                actor_user=request.user,
                use_letterhead=use_letterhead,
                base_url=request.build_absolute_uri("/").rstrip("/"),
            )
        except Exception as e:
            return Response({"error": f"Failed to send email: {str(e)}"}, status=400)

        return Response({"message": "Email sent successfully."}, status=200)

from .models import EmailAccount, EmailMessage as CRMEmailMessage
from .serializers import EmailAccountSerializer, EmailMessageSerializer

class EmailAccountViewSet(CompanyScopedModelViewSet):
    serializer_class = EmailAccountSerializer
    queryset = EmailAccount.objects.select_related("company", "user")
    
    @action(detail=False, methods=["post"], url_path="auth-url")
    def auth_url(self, request):
        provider = request.data.get("provider")
        if provider != "google":
            return Response({"error": "Only Google is supported right now"}, status=400)
            
        from django.conf import settings
        import urllib.parse
        
        client_id = getattr(settings, 'GOOGLE_CLIENT_ID', None)
        if not client_id:
            return Response({"error": "Google Client ID not configured"}, status=500)
            
        redirect_uri = request.data.get("redirect_uri", f"{getattr(settings, 'FRONTEND_URL', 'http://localhost:3000')}/api/auth/callback/google")
        
        params = {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "https://www.googleapis.com/auth/userinfo.email https://www.googleapis.com/auth/gmail.send https://www.googleapis.com/auth/gmail.readonly",
            "access_type": "offline",
            "prompt": "consent",
        }
        url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode(params)
        return Response({"url": url})

    @action(detail=False, methods=["post"], url_path="callback")
    def callback(self, request):
        from django.conf import settings
        import requests
        
        code = request.data.get("code")
        redirect_uri = request.data.get("redirect_uri", f"{getattr(settings, 'FRONTEND_URL', 'http://localhost:3000')}/api/auth/callback/google")
        
        if not code:
            return Response({"error": "Authorization code missing"}, status=400)
        
        client_id = getattr(settings, 'GOOGLE_CLIENT_ID', None)
        client_secret = getattr(settings, 'GOOGLE_CLIENT_SECRET', None)
        
        # Exchange code for tokens
        token_res = requests.post("https://oauth2.googleapis.com/token", data={
            "client_id": client_id,
            "client_secret": client_secret,
            "code": code,
            "grant_type": "authorization_code",
            "redirect_uri": redirect_uri
        })
        
        if not token_res.ok:
            return Response({"error": "Failed to exchange code", "details": token_res.json()}, status=400)
            
        token_data = token_res.json()
        access_token = token_data.get("access_token")
        refresh_token = token_data.get("refresh_token")
        
        # Get user info
        user_info_res = requests.get("https://www.googleapis.com/oauth2/v2/userinfo", headers={
            "Authorization": f"Bearer {access_token}"
        })
        if not user_info_res.ok:
            return Response({"error": "Failed to fetch user info"}, status=400)
            
        user_email = user_info_res.json().get("email")
        
        account, created = EmailAccount.objects.update_or_create(
            user=request.user,
            email_address=user_email,
            defaults={
                "company": request.user.company,
                "provider": "google",
                "access_token": access_token,
                "is_active": True
            }
        )
        
        # Only update refresh_token if Google actually sent a new one
        if refresh_token:
            account.refresh_token = refresh_token
            account.save(update_fields=["refresh_token"])
            
        return Response(EmailAccountSerializer(account, context={"request": request}).data)

class EmailMessageViewSet(CompanyScopedModelViewSet):
    serializer_class = EmailMessageSerializer
    queryset = CRMEmailMessage.objects.select_related("company", "account", "lead", "customer")
    search_fields = ("subject", "body_text", "from_address")
    ordering_fields = ("received_at", "created_at")
    ordering = ("-received_at",)

    def apply_business_filters(self, queryset):
        lead_id = self.request.query_params.get("lead")
        customer_id = self.request.query_params.get("customer")
        deal_id = self.request.query_params.get("deal")
        project_id = self.request.query_params.get("project")
        
        if lead_id:
            queryset = queryset.filter(lead_id=lead_id)
        if customer_id:
            queryset = queryset.filter(customer_id=customer_id)
        if deal_id:
            queryset = queryset.filter(deal_id=deal_id)
        if project_id:
            queryset = queryset.filter(project_id=project_id)
            
        return queryset

from .models import CalendarAccount, BookingLink
from .serializers import CalendarAccountSerializer, BookingLinkSerializer

class CampaignViewSet(CompanyScopedModelViewSet):
    serializer_class = CampaignSerializer
    queryset = Campaign.objects.select_related("company", "created_by")
    search_fields = ("name", "subject")
    ordering_fields = ("created_at", "name", "status")
    ordering = ("-created_at",)

    @action(detail=True, methods=["post"], url_path="send-test")
    def send_test_email(self, request, pk=None):
        campaign = self.get_object()
        test_email = request.data.get("email")
        
        if not test_email:
            return Response({"error": "Test email address is required."}, status=400)
            
        try:
            send_crm_email(
                company=request.user.company,
                subject_template=campaign.subject,
                body_template=campaign.body_html,
                lead=None,
                customer=None,
                to_email=test_email,
                actor_user=request.user,
            )
            return Response({"status": "Test email sent successfully"})
        except Exception as e:
            return Response({"error": str(e)}, status=500)

    @action(detail=True, methods=["post"], url_path="schedule")
    def schedule_campaign(self, request, pk=None):
        import dateutil.parser
        
        campaign = self.get_object()
        scheduled_at_str = request.data.get("scheduled_at")
        
        if not scheduled_at_str:
            return Response({"error": "scheduled_at timestamp is required."}, status=400)
            
        try:
            scheduled_at = dateutil.parser.parse(scheduled_at_str)
        except Exception:
            return Response({"error": "Invalid timestamp format."}, status=400)
            
        campaign.status = Campaign.Status.SCHEDULED
        campaign.scheduled_at = scheduled_at
        campaign.save(update_fields=["status", "scheduled_at"])
        
        return Response({"status": "Campaign scheduled successfully", "scheduled_at": scheduled_at})

    @action(detail=True, methods=["post"], url_path="send")
    def send_campaign(self, request, pk=None):
        import time
        from django.utils import timezone as dj_timezone

        campaign = self.get_object()
        if campaign.status != Campaign.Status.DRAFT:
            return Response({"error": "Only draft campaigns can be sent."}, status=400)

        # Basic recipient filtering
        recipients = []
        if campaign.target_audience == "all_leads":
            recipients = Lead.objects.filter(company=request.user.company, email__isnull=False).exclude(email="")
        elif campaign.target_audience == "qualified_leads":
            recipients = Lead.objects.filter(company=request.user.company, status="qualified", email__isnull=False).exclude(email="")
        elif campaign.target_audience == "all_customers":
            recipients = Customer.objects.filter(company=request.user.company, email__isnull=False).exclude(email="")
        else:
            recipients = Lead.objects.filter(company=request.user.company, email__isnull=False).exclude(email="")

        if not recipients:
            return Response({"error": "No valid recipients found for this audience."}, status=400)

        campaign.status = Campaign.Status.SENDING
        campaign.save(update_fields=["status"])

        sent_count = 0
        failed_count = 0
        for rec in recipients:
            try:
                send_crm_email(
                    company=request.user.company,
                    subject_template=campaign.subject,
                    body_template=campaign.body_html,
                    lead=rec if isinstance(rec, Lead) else None,
                    customer=rec if isinstance(rec, Customer) else None,
                    to_email=rec.email,
                    actor_user=request.user,
                )
                sent_count += 1
            except Exception:
                failed_count += 1

            time.sleep(0.1)

        campaign.sent_count = sent_count
        campaign.failed_count = failed_count
        campaign.sent_at = dj_timezone.now()
        campaign.status = Campaign.Status.COMPLETED
        campaign.save(update_fields=["sent_count", "failed_count", "sent_at", "status"])

        return Response({
            "message": "Campaign sent successfully",
            "sent": sent_count,
            "failed": failed_count
        })

class CalendarAccountViewSet(CompanyScopedModelViewSet):
    serializer_class = CalendarAccountSerializer
    queryset = CalendarAccount.objects.select_related("company", "user")
    
    @action(detail=False, methods=["post"], url_path="connect")
    def connect(self, request):
        provider = request.data.get("provider")
        if provider not in ["google", "outlook", "apple"]:
            return Response({"error": "Invalid provider"}, status=400)
            
        import uuid
        account_email = request.data.get("account_email", f"{request.user.username}@{provider}.com")
        
        account, created = CalendarAccount.objects.update_or_create(
            user=request.user,
            account_email=account_email,
            defaults={
                "company": request.user.company,
                "provider": provider,
                "is_active": True
            }
        )
        return Response(CalendarAccountSerializer(account, context={"request": request}).data)

class BookingLinkViewSet(CompanyScopedModelViewSet):
    serializer_class = BookingLinkSerializer
    queryset = BookingLink.objects.select_related("company", "user")
    lookup_field = "slug"

from rest_framework.permissions import AllowAny

class PublicBookingView(APIView):
    permission_classes = [AllowAny]
    
    def get(self, request, slug):
        link = BookingLink.objects.filter(slug=slug, is_active=True).select_related("user", "company").first()
        if not link:
            return Response({"error": "Booking link not found"}, status=404)
            
        return Response({
            "name": link.name,
            "description": link.description,
            "duration_minutes": link.duration_minutes,
            "user_name": link.user.get_full_name() or link.user.username,
            "company_name": link.company.name
        })
        
    def post(self, request, slug):
        link = BookingLink.objects.filter(slug=slug, is_active=True).first()
        if not link:
            return Response({"error": "Booking link not found"}, status=404)
            
        # In a real system, we'd use Calendar API to book the event
        # Here we mock it by creating an Activity/Task
        name = request.data.get("name")
        email = request.data.get("email")
        date_str = request.data.get("date")
        time_str = request.data.get("time")
        
        if not all([name, email, date_str, time_str]):
            return Response({"error": "Missing required fields"}, status=400)
            
        # Create a lead if doesn't exist
        lead, _ = Lead.objects.get_or_create(
            company=link.company,
            email=email,
            defaults={"name": name, "assigned_to": link.user}
        )
        
        description = f"Meeting booked by {name} ({email}) for {date_str} at {time_str} ({link.duration_minutes} mins)."
        
        Activity.objects.create(
            company=link.company,
            lead=lead,
            activity_type=Activity.ActivityType.MEETING,
            description=description,
            created_by=link.user
        )
        
        return Response({"message": "Booking successful", "description": description})

class AIAssistantView(APIView):
    permission_classes = [IsAuthenticated]
    
    def post(self, request):
        import os
        import requests
        
        action = request.data.get("action")
        context = request.data.get("context", "")
        prompt = request.data.get("prompt", "")
        
        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            return Response({"error": "GEMINI_API_KEY is not configured."}, status=503)
            
        user = request.user
        
        if action == "draft_email":
            sys_prompt = f"You are Lumeo AI, an intelligent CRM assistant drafting an email for {user.first_name} ({user.role}).\n"
            sys_prompt += f"Draft a professional email based on this instruction/subject: {prompt}\n"
            sys_prompt += "Return ONLY the email body text. Do not include markdown formatting or json blocks."
            
        elif action == "summarize":
            if not context:
                return Response({"error": "No context provided for summarization"}, status=400)
            sys_prompt = f"Summarize the following notes/activities concisely into a few key bullet points:\n{context}"
            
        elif action == "executive_brief":
            if not context:
                return Response({"error": "No context provided for executive brief"}, status=400)
            sys_prompt = f"Provide a short, professional executive brief on the following CRM timeline history. Format with 'Status', 'Key Points', and 'Next Steps' using Markdown.\n{context}"
        else:
            return Response({"error": "Unknown action"}, status=400)
            
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
        payload = {
            "contents": [{"role": "user", "parts": [{"text": sys_prompt}]}],
            "generationConfig": {"temperature": 0.7}
        }
        
        import time
        for attempt in range(3):
            try:
                resp = requests.post(url, json=payload, timeout=10)
                resp_data = resp.json()
                if resp.status_code == 200:
                    reply = resp_data["candidates"][0]["content"]["parts"][0]["text"]
                    return Response({"result": reply})
                elif resp.status_code == 503 and attempt < 2:
                    time.sleep(1)
                    continue
                else:
                    return Response({"error": f"Gemini Error: {resp_data.get('error', {}).get('message')}"}, status=400)
            except Exception as e:
                return Response({"error": str(e)}, status=500)
                
        return Response({"error": "API overloaded"}, status=503)

class TicketViewSet(CompanyScopedModelViewSet):
    serializer_class = TicketSerializer
    queryset = Ticket.objects.select_related("company", "customer", "assigned_to").prefetch_related("comments", "comments__author")
    search_fields = ("subject", "description")
    ordering_fields = ("created_at", "updated_at", "status", "priority")
    ordering = ("-created_at",)
    filterset_fields = ("status", "priority", "assigned_to", "customer")

class TicketCommentViewSet(ModelViewSet):
    serializer_class = TicketCommentSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = None

    def get_queryset(self):
        ticket_id = self.kwargs.get("ticket_pk")
        qs = TicketComment.objects.select_related("ticket", "author")
        if ticket_id:
            qs = qs.filter(ticket_id=ticket_id, ticket__company=self.request.user.company)
        else:
            qs = qs.filter(ticket__company=self.request.user.company)
        return qs

    def perform_create(self, serializer):
        ticket_id = self.kwargs.get("ticket_pk")
        ticket = get_object_or_404(Ticket, pk=ticket_id, company=self.request.user.company)
        if hasattr(self.request.user, "role") and self.request.user.role == "CUSTOMER":
            customer = getattr(self.request.user, "customer_profile", None)
            if ticket.customer != customer:
                raise PermissionDenied("You can only comment on your own tickets.")
        serializer.save(author=self.request.user, ticket=ticket)



class PublicQuoteView(APIView):
    permission_classes = []

    def get(self, request, token):
        quote = get_object_or_404(Quote, public_token=token)
        serializer = QuoteSerializer(quote, context={'request': request})
        return Response(serializer.data)

    def post(self, request, token):
        quote = get_object_or_404(Quote, public_token=token)
        
        signature_data = request.data.get("signature_data")
        signed_by_name = request.data.get("signed_by_name")
        
        if not signature_data or not signed_by_name:
            return Response({"error": "Signature and name are required"}, status=400)

        quote.signature_data = signature_data
        quote.signed_by_name = signed_by_name
        quote.signed_at = dj_timezone.now()
        quote.signed_by_ip = request.META.get('REMOTE_ADDR')
        quote.status = Quote.Status.ACCEPTED
        quote.save(update_fields=["signature_data", "signed_by_name", "signed_at", "signed_by_ip", "status"])

        return Response({"message": "Quote signed successfully"})

class PublicInvoiceView(APIView):
    permission_classes = []

    def get(self, request, token):
        from .serializers import PublicInvoiceSerializer
        invoice = get_object_or_404(Invoice, public_token=token)
        serializer = PublicInvoiceSerializer(invoice, context={'request': request})
        return Response(serializer.data)

    def post(self, request, token):
        invoice = get_object_or_404(Invoice, public_token=token)
        
        signature_data = request.data.get("signature_data")
        signed_by_name = request.data.get("signed_by_name")
        
        if not signature_data or not signed_by_name:
            return Response({"error": "Signature and name are required"}, status=400)

        invoice.signature_data = signature_data
        invoice.signed_by_name = signed_by_name
        invoice.signed_at = dj_timezone.now()
        invoice.signed_by_ip = request.META.get('REMOTE_ADDR')
        # We don't automatically set Invoice to PAID, because they still need to pay.
        invoice.save(update_fields=["signature_data", "signed_by_name", "signed_at", "signed_by_ip"])

        return Response({"message": "Invoice signed successfully"})

import razorpay

class PublicInvoicePayView(APIView):
    permission_classes = []

    def post(self, request, token):
        invoice = get_object_or_404(Invoice, public_token=token)
        company = invoice.company
        
        if not company.razorpay_key_id or not company.razorpay_key_secret:
            return Response({"error": "Payment gateway not configured for this company."}, status=503)

        if invoice.amount_due <= 0:
            return Response({"error": "Invoice is already fully paid"}, status=400)
            
        amount_in_cents = int(float(invoice.amount_due) * 100)
        currency_code = company.currency or "USD"
        
        try:
            client = razorpay.Client(auth=(company.razorpay_key_id, company.razorpay_key_secret))
            data = {
                "amount": amount_in_cents,
                "currency": currency_code,
                "receipt": str(invoice.invoice_number),
            }
            payment = client.order.create(data=data)
            return Response({
                "order_id": payment["id"],
                "amount": amount_in_cents,
                "currency": currency_code,
                "key": company.razorpay_key_id
            })
        except Exception as e:
            return Response({"error": f"Payment initialization failed: {str(e)}"}, status=500)

class PublicInvoiceVerifyPaymentView(APIView):
    permission_classes = []

    def post(self, request, token):
        invoice = get_object_or_404(Invoice, public_token=token)
        company = invoice.company
        
        razorpay_payment_id = request.data.get('razorpay_payment_id')
        razorpay_order_id = request.data.get('razorpay_order_id')
        razorpay_signature = request.data.get('razorpay_signature')
        
        if not company.razorpay_key_id or not company.razorpay_key_secret:
            return Response({"error": "Payment gateway not configured."}, status=503)
            
        client = razorpay.Client(auth=(company.razorpay_key_id, company.razorpay_key_secret))
        
        try:
            client.utility.verify_payment_signature({
                'razorpay_order_id': razorpay_order_id,
                'razorpay_payment_id': razorpay_payment_id,
                'razorpay_signature': razorpay_signature
            })
            
            # Fetch the actual payment amount from Razorpay
            payment_info = client.payment.fetch(razorpay_payment_id)
            amount_paid = payment_info['amount'] / 100.0
            
            import uuid
            receipt_number = f"REC-{uuid.uuid4().hex[:6].upper()}"
            
            from .models import InvoicePayment
            InvoicePayment.objects.create(
                invoice=invoice,
                amount=amount_paid,
                payment_method="Razorpay",
                transaction_id=razorpay_payment_id,
                receipt_number=receipt_number,
                notes="Online Payment via Public Link"
            )
            
            if invoice.amount_due <= 0:
                invoice.status = Invoice.Status.PAID
            else:
                invoice.status = Invoice.Status.PARTIALLY_PAID
            invoice.save(update_fields=['status'])
            
            return Response({"message": "Payment successful."})
        except razorpay.errors.SignatureVerificationError:
            return Response({"error": "Invalid payment signature."}, status=400)
        except Exception as e:
            return Response({"error": str(e)}, status=500)

import requests

def get_paypal_access_token(client_id, secret):
    # Try Live first
    response = requests.post(
        "https://api-m.paypal.com/v1/oauth2/token",
        auth=(client_id, secret),
        data={"grant_type": "client_credentials"}
    )
    if response.status_code == 200:
        return response.json()["access_token"], "https://api-m.paypal.com"
        
    # Try Sandbox
    response = requests.post(
        "https://api-m.sandbox.paypal.com/v1/oauth2/token",
        auth=(client_id, secret),
        data={"grant_type": "client_credentials"}
    )
    if response.status_code == 200:
        return response.json()["access_token"], "https://api-m.sandbox.paypal.com"
        
    raise Exception("Invalid PayPal credentials")

class PublicInvoicePaypalPayView(APIView):
    permission_classes = []

    def post(self, request, token):
        invoice = get_object_or_404(Invoice, public_token=token)
        company = invoice.company
        
        if not company.paypal_client_id or not company.paypal_secret:
            return Response({"error": "PayPal not configured for this company."}, status=503)

        if invoice.amount_due <= 0:
            return Response({"error": "Invoice is already fully paid"}, status=400)
            
        currency_code = company.currency or "USD"
        amount = str(float(invoice.amount_due))
        
        try:
            access_token, base_url = get_paypal_access_token(company.paypal_client_id, company.paypal_secret)
            
            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {access_token}"
            }
            
            payload = {
                "intent": "CAPTURE",
                "purchase_units": [
                    {
                        "reference_id": str(invoice.invoice_number),
                        "amount": {
                            "currency_code": currency_code,
                            "value": amount
                        },
                        "description": f"Invoice {invoice.invoice_number}"
                    }
                ],
                "payment_source": {
                    "paypal": {
                        "experience_context": {
                            "return_url": request.data.get("return_url", ""),
                            "cancel_url": request.data.get("cancel_url", "")
                        }
                    }
                }
            }
            
            response = requests.post(f"{base_url}/v2/checkout/orders", headers=headers, json=payload)
            if response.status_code not in (200, 201):
                raise Exception(response.text)
                
            order_data = response.json()
            
            approve_link = next((link["href"] for link in order_data.get("links", []) if link["rel"] == "approve"), None)
            
            return Response({
                "order_id": order_data["id"],
                "approve_link": approve_link,
                "client_id": company.paypal_client_id,
                "environment": "production" if "sandbox" not in base_url else "sandbox",
                "currency": currency_code
            })
        except Exception as e:
            return Response({"error": f"PayPal initialization failed: {str(e)}"}, status=500)

class PublicInvoiceVerifyPaypalPaymentView(APIView):
    permission_classes = []

    def post(self, request, token):
        invoice = get_object_or_404(Invoice, public_token=token)
        company = invoice.company
        
        paypal_order_id = request.data.get('paypal_order_id')
        
        if not company.paypal_client_id or not company.paypal_secret:
            return Response({"error": "PayPal not configured."}, status=503)
            
        try:
            access_token, base_url = get_paypal_access_token(company.paypal_client_id, company.paypal_secret)
            
            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {access_token}"
            }
            
            # Capture the payment
            response = requests.post(f"{base_url}/v2/checkout/orders/{paypal_order_id}/capture", headers=headers)
            
            if response.status_code not in (200, 201):
                raise Exception(response.text)
                
            capture_data = response.json()
            
            # Extract payment amount
            try:
                capture = capture_data['purchase_units'][0]['payments']['captures'][0]
                amount_paid = float(capture['amount']['value'])
                transaction_id = capture['id']
                status = capture['status']
            except (KeyError, IndexError):
                return Response({"error": "Failed to parse capture details from PayPal"}, status=500)
            
            if status != 'COMPLETED':
                return Response({"error": f"Payment was not completed. Status: {status}"}, status=400)
            
            import uuid
            receipt_number = f"REC-{uuid.uuid4().hex[:6].upper()}"
            
            from .models import InvoicePayment
            InvoicePayment.objects.create(
                invoice=invoice,
                amount=amount_paid,
                payment_method="PayPal",
                transaction_id=transaction_id,
                receipt_number=receipt_number,
                notes="Online Payment via PayPal"
            )
            
            if invoice.amount_due <= 0:
                invoice.status = Invoice.Status.PAID
            else:
                invoice.status = Invoice.Status.PARTIALLY_PAID
            invoice.save(update_fields=['status'])
            
            return Response({"message": "Payment successful."})
        except Exception as e:
            return Response({"error": str(e)}, status=500)


# ── Orders ───────────────────────────────────────────────────────────────────

class OrderViewSet(CompanyScopedModelViewSet):
    serializer_class = OrderSerializer
    queryset = Order.objects.select_related("company", "customer", "created_by").prefetch_related("items")
    search_fields = ("order_number", "customer__name")
    ordering_fields = ("created_at", "total", "status")
    ordering = ("-created_at",)

    def apply_business_filters(self, queryset):
        status_val = self.request.query_params.get("status")
        if status_val:
            queryset = queryset.filter(status=status_val)
        customer_id = self.request.query_params.get("customer")
        if customer_id:
            queryset = queryset.filter(customer_id=customer_id)
        return queryset


# ── Events ───────────────────────────────────────────────────────────────────

class EventDateFilter(FilterSet):
    start_from = IsoDateTimeFilter(field_name="start_time", lookup_expr="gte")
    start_before = IsoDateTimeFilter(field_name="start_time", lookup_expr="lt")

    class Meta:
        model = Event
        fields = ()


class EventViewSet(CompanyScopedModelViewSet):
    serializer_class = EventSerializer
    queryset = Event.objects.select_related("company", "organizer")
    filterset_class = EventDateFilter
    search_fields = ("title", "description", "location")
    ordering_fields = ("start_time", "created_at", "title", "id")
    ordering = ("start_time",)

    def apply_business_filters(self, queryset):
        is_virtual = self.request.query_params.get("is_virtual")
        if is_virtual is not None:
            queryset = queryset.filter(is_virtual=is_virtual.lower() in ("true", "1"))
        upcoming = self.request.query_params.get("upcoming")
        if upcoming:
            from django.utils import timezone as dj_tz
            queryset = queryset.filter(start_time__gte=dj_tz.now())
        return queryset

    @action(detail=False, methods=["post"], url_path="send-daily-schedule")
    def send_daily_schedule(self, request):
        """
        Trigger sending today's schedule email to all company members.
        Available to managers / admins.
        """
        if not request.user.has_management_access:
            return Response(
                {"detail": "Only managers or admins can broadcast the daily team schedule."},
                status=status.HTTP_403_FORBIDDEN,
            )
        from crm.tasks import send_daily_morning_schedule_email
        result = send_daily_morning_schedule_email(company_id=request.user.company_id)
        return Response(result)


# ── Notice Board ─────────────────────────────────────────────────────────────

class NoticeViewSet(CompanyScopedModelViewSet):
    serializer_class = NoticeSerializer
    queryset = Notice.objects.select_related("company", "author")
    search_fields = ("title", "content")
    ordering_fields = ("created_at", "is_pinned", "title")
    ordering = ("-is_pinned", "-created_at")

    def apply_business_filters(self, queryset):
        pinned = self.request.query_params.get("pinned")
        if pinned is not None:
            queryset = queryset.filter(is_pinned=pinned.lower() in ("true", "1"))
        return queryset


class VendorViewSet(CompanyScopedModelViewSet):
    serializer_class = VendorSerializer
    queryset = Vendor.objects.all()
    search_fields = ("name", "email", "phone", "tax_id")
    ordering_fields = ("name", "created_at")
    ordering = ("name",)


class PurchaseOrderViewSet(CompanyScopedModelViewSet):
    serializer_class = PurchaseOrderSerializer
    queryset = PurchaseOrder.objects.select_related("vendor", "assigned_to").prefetch_related("items")
    search_fields = ("po_number", "vendor__name")
    ordering_fields = ("created_at", "issue_date", "po_number", "total_amount")
    ordering = ("-created_at",)
    
    def apply_business_filters(self, queryset):
        status = self.request.query_params.get("status")
        vendor_id = self.request.query_params.get("vendor") or self.request.query_params.get("vendor_id")
        
        if status:
            queryset = queryset.filter(status=status)
        if vendor_id:
            queryset = queryset.filter(vendor_id=vendor_id)
            
        return queryset

    @action(detail=True, methods=["post"])
    def change_status(self, request, pk=None):
        po = self.get_object()
        new_status = request.data.get("status")
        
        if new_status not in dict(PurchaseOrder.Status.choices):
            return Response({"error": "Invalid status."}, status=400)
            
        po.status = new_status
        po.save()
        
        serializer = self.get_serializer(po)
        return Response(serializer.data)

    @action(detail=True, methods=["post"])
    def convert_to_bill(self, request, pk=None):
        from .models import Bill, BillItem
        from django.utils.crypto import get_random_string
        from django.utils import timezone
        
        po = self.get_object()
        
        if po.bills.exists():
            return Response({"error": "A bill already exists for this purchase order."}, status=400)
            
        if po.status not in [PurchaseOrder.Status.APPROVED, PurchaseOrder.Status.SENT]:
            return Response({"error": "Only approved or sent purchase orders can be converted to bills."}, status=400)
            
        from django.db import transaction

        from .serializers import BillSerializer

        regime = Bill.default_tax_regime(po.company)
        vendor_tax_id = re.sub(r"[\s-]", "", po.vendor.tax_id or "").upper()
        if not BillSerializer.tax_id_is_valid(regime, vendor_tax_id):
            vendor_tax_id = ""
        with transaction.atomic():
            bill = Bill.objects.create(
                company=po.company,
                vendor=po.vendor,
                purchase_order=po,
                bill_number=Bill.next_bill_number(po.company),
                bill_date=timezone.now().date(),
                due_date=po.expected_delivery_date,
                status=Bill.Status.DRAFT,
                tax_regime=regime,
                vendor_tax_id=vendor_tax_id,
                currency=po.currency or po.company.currency,
                exchange_rate=po.exchange_rate or 1,
                place_of_supply=(po.company.state or "") if regime == Bill.TaxRegime.IN_GST else "",
                payment_terms=po.vendor.payment_terms or "Net 30",
                notes=f"Converted from Purchase Order {po.po_number}"
            )

            for item in po.items.all():
                BillItem.objects.create(
                    bill=bill,
                    description=item.description,
                    quantity=item.quantity,
                    unit_price=item.unit_price,
                    tax_rate=item.tax_rate,
                )

            bill.recalculate_totals()
            bill.save()

            
        po.status = PurchaseOrder.Status.BILLED
        po.save()
        
        return Response({"status": "success", "bill_id": bill.id, "bill_number": bill.bill_number})

    @action(detail=True, methods=['get'])
    def pdf(self, request, pk=None):
        po = self.get_object()
        return generate_pdf_response(po, doc_type="Purchase Order")


class IncomeViewSet(CompanyScopedModelViewSet):
    serializer_class = IncomeSerializer
    queryset = Income.objects.select_related("created_by")
    search_fields = ("title", "received_from", "reference", "notes")
    ordering_fields = ("date", "amount", "title", "created_at")
    ordering = ("-date", "-created_at")

    def perform_create(self, serializer):
        serializer.save(
            company=self.request.user.company,
            created_by=self.request.user
        )

    def apply_business_filters(self, queryset):
        category = self.request.query_params.get("category")
        payment_method = self.request.query_params.get("payment_method")
        year = self.request.query_params.get("year")
        month = self.request.query_params.get("month")

        if category:
            queryset = queryset.filter(category=category)
        if payment_method:
            queryset = queryset.filter(payment_method=payment_method)
        if year:
            try:
                queryset = queryset.filter(date__year=int(year))
            except (ValueError, TypeError):
                pass
        if month:
            try:
                queryset = queryset.filter(date__month=int(month))
            except (ValueError, TypeError):
                pass

        return queryset


# ── Delivery Notes ───────────────────────────────────────────────────────────

class DeliveryNoteViewSet(CompanyScopedModelViewSet):
    serializer_class = DeliveryNoteSerializer
    queryset = (
        DeliveryNote.objects
        .select_related("company", "customer", "source_invoice", "source_quote", "source_order", "created_by")
        .prefetch_related("items")
    )
    search_fields = ("delivery_note_number", "reference_number", "customer_name", "customer__name", "driver_name")
    ordering_fields = ("delivery_date", "created_at", "delivery_note_number", "status")
    ordering = ("-delivery_date", "-created_at")

    def apply_business_filters(self, queryset):
        status_val = self.request.query_params.get("status")
        if status_val:
            queryset = queryset.filter(status=status_val)
        customer_id = self.request.query_params.get("customer")
        if customer_id:
            queryset = queryset.filter(customer_id=customer_id)
        return queryset

    @action(detail=False, methods=["get"], url_path="check-number")
    def check_number(self, request):
        number = (request.query_params.get("number") or "").strip()
        exclude_id = request.query_params.get("exclude_id")
        if not number:
            return Response({"available": True, "exists": False, "number": ""})
        qs = DeliveryNote.objects.filter(company=request.user.company, delivery_note_number__iexact=number)
        if exclude_id:
            try:
                qs = qs.exclude(pk=int(exclude_id))
            except (TypeError, ValueError):
                pass
        exists = qs.exists()
        return Response({"available": not exists, "exists": exists, "number": number})

    @action(detail=False, methods=["post"], url_path="from-source")
    def create_from_source(self, request):
        source_type = (request.data.get("source_type") or "").strip().lower()
        source_id = request.data.get("source_id")
        if source_type not in ("invoice", "quote", "order") or not source_id:
            return Response({"detail": "source_type ('invoice'|'quote'|'order') and source_id are required."}, status=400)

        company = request.user.company
        customer = None
        customer_name = ""
        customer_email = ""
        customer_phone = ""
        delivery_address = (request.data.get("delivery_address") or "").strip()
        reference_number = ""
        items_payload = []
        fk_kwargs = {}

        if source_type == "invoice":
            src = get_object_or_404(Invoice.objects.select_related("customer").prefetch_related("items"), pk=source_id, company=company)
            fk_kwargs["source_invoice"] = src
            reference_number = src.invoice_number
            customer = src.customer
            for it in src.items.all():
                items_payload.append({
                    "product": it.product_id,
                    "name": it.name,
                    "description": it.description or "",
                    "quantity": it.quantity,
                    "unit": it.unit or "",
                })
        elif source_type == "quote":
            src = get_object_or_404(Quote.objects.select_related("customer").prefetch_related("items"), pk=source_id, company=company)
            fk_kwargs["source_quote"] = src
            reference_number = src.quote_number
            customer = src.customer
            for it in src.items.all():
                items_payload.append({
                    "product": it.product_id,
                    "name": it.name,
                    "description": it.description or "",
                    "quantity": it.quantity,
                    "unit": it.unit or "",
                })
        else:
            src = get_object_or_404(Order.objects.select_related("customer").prefetch_related("items"), pk=source_id, company=company)
            fk_kwargs["source_order"] = src
            reference_number = src.order_number
            customer = src.customer
            for it in src.items.all():
                items_payload.append({
                    "product": it.product_id,
                    "name": it.name,
                    "description": it.description or "",
                    "quantity": it.quantity,
                    "unit": "",
                })

        if customer:
            customer_name = customer.name
            customer_email = customer.email
            customer_phone = customer.phone
            if not delivery_address and isinstance(customer.custom_data, dict):
                delivery_address = customer.custom_data.get("address", "") or ""
        elif source_type == "quote":
            customer_name = getattr(src, "client_name", "") or ""
            customer_email = getattr(src, "client_email", "") or ""
            customer_phone = getattr(src, "client_phone", "") or ""
            if not delivery_address:
                delivery_address = getattr(src, "client_address", "") or ""

        payload = {
            "customer": customer.id if customer else None,
            "customer_name": customer_name,
            "customer_email": customer_email,
            "customer_phone": customer_phone,
            "reference_number": (request.data.get("reference_number") or reference_number).strip(),
            "delivery_address": delivery_address,
            "delivery_note_number": (request.data.get("delivery_note_number") or "").strip(),
            "driver_name": (request.data.get("driver_name") or "").strip(),
            "vehicle_number": (request.data.get("vehicle_number") or "").strip(),
            "notes": (request.data.get("notes") or "").strip(),
            "terms": (request.data.get("terms") or "").strip(),
            "items": items_payload,
        }
        if request.data.get("delivery_date"):
            payload["delivery_date"] = request.data.get("delivery_date")

        serializer = DeliveryNoteSerializer(data=payload, context={"request": request})
        serializer.is_valid(raise_exception=True)
        note = serializer.save(company=company, created_by=request.user, **fk_kwargs)
        return Response(DeliveryNoteSerializer(note, context={"request": request}).data, status=201)


class PublicDeliveryNoteView(APIView):
    permission_classes = []

    def get(self, request, token):
        note = get_object_or_404(
            DeliveryNote.objects.select_related("company", "customer", "source_invoice", "source_quote", "source_order").prefetch_related("items"),
            public_token=token,
        )
        return Response(DeliveryNoteSerializer(note, context={"request": request}).data)

    def post(self, request, token):
        note = get_object_or_404(DeliveryNote, public_token=token)
        signature_data = request.data.get("receiver_signature") or ""
        received_by_name = (request.data.get("received_by_name") or "").strip()
        if not signature_data or not received_by_name:
            return Response({"error": "Signature and receiver name are required"}, status=400)

        note.receiver_signature = signature_data
        note.received_by_name = received_by_name
        note.received_at = dj_timezone.now()
        note.status = DeliveryNote.Status.DELIVERED
        note.save(update_fields=["receiver_signature", "received_by_name", "received_at", "status", "updated_at"])
        return Response({"message": "Delivery confirmed and signed successfully"})

