from .sharing import DocumentShareView, PublicDocumentPdfView
from rest_framework_nested import routers
from rest_framework.routers import DefaultRouter
from django.urls import path

from .views import (
    ExchangeRateView,
    CustomerViewSet,
    DealViewSet,
    LeadViewSet,
    NoteViewSet,
    TaskViewSet,
    GlobalSearchView,
    ActivityViewSet,
    AttachmentViewSet,
    ProductViewSet,
    QuoteViewSet,
    QuoteTemplateViewSet,
    InvoiceViewSet,
    UnitViewSet,
    PaymentMethodViewSet,
    InvoiceSettingsViewSet,
    CustomFieldDefinitionViewSet,
    WorkflowRuleViewSet,
    WorkflowSequenceViewSet,
    SMTPConfigViewSet,
    EmailTemplateViewSet,
    WebhookSubscriptionViewSet,
    WebhookDeliveryLogViewSet,
    EmailSendView,
    EmailAccountViewSet,
    EmailMessageViewSet,
    CalendarAccountViewSet,
    BookingLinkViewSet,
    PublicBookingView,
    AIAssistantView,
    CampaignViewSet,
    TicketViewSet,
    TicketCommentViewSet,
    QuoteViewSet,
    InvoiceViewSet,
    PublicQuoteView,
    PublicInvoiceView,
    PublicInvoicePayView,
    PublicInvoiceVerifyPaymentView,
    PublicInvoicePaypalPayView,
    PublicInvoiceVerifyPaypalPaymentView,
    OrderViewSet,
    DeliveryNoteViewSet,
    PublicDeliveryNoteView,
    EventViewSet,
    NoticeViewSet,
    ServiceCategoryViewSet,
    ProjectViewSet,
    TimesheetViewSet,
    VendorViewSet,
    PurchaseOrderViewSet,
    BillViewSet,
    WhatsAppMessageViewSet,
    IncomeViewSet,
)

from .ai_views import AIChatView, AIEmailDraftView
from .integrations import (
    GoogleOAuthURLView, GoogleOAuthCallbackView, GooglePubSubWebhookView,
    FacebookOAuthURLView, FacebookOAuthCallbackView, FacebookConnectPageView, FacebookDisconnectPageView
)

app_name = "crm"


router = DefaultRouter()
router.register("service-categories", ServiceCategoryViewSet, basename="service-category")
router.register("leads", LeadViewSet, basename="lead")
router.register("customers", CustomerViewSet, basename="customer")
router.register("projects", ProjectViewSet, basename="project")
router.register("timesheets", TimesheetViewSet, basename="timesheet")
router.register("deals", DealViewSet, basename="deal")
router.register("tasks", TaskViewSet, basename="task")
router.register("notes", NoteViewSet, basename="note")
router.register("activities", ActivityViewSet, basename="activity")
router.register("attachments", AttachmentViewSet, basename="attachment")
router.register("products", ProductViewSet, basename="product")
router.register("quotes", QuoteViewSet, basename="quote")
router.register("quote-templates", QuoteTemplateViewSet, basename="quote-template")
router.register("invoices", InvoiceViewSet, basename="invoice")
router.register("invoice-settings", InvoiceSettingsViewSet, basename="invoice-settings")
router.register("units", UnitViewSet, basename="unit")
router.register("payment-methods", PaymentMethodViewSet, basename="payment-method")
router.register("custom-fields", CustomFieldDefinitionViewSet, basename="custom-field")
router.register("workflow-rules", WorkflowRuleViewSet, basename="workflow-rule")
router.register("workflow-sequences", WorkflowSequenceViewSet, basename="workflow-sequence")
router.register("smtp-config", SMTPConfigViewSet, basename="smtp-config")
router.register("email-templates", EmailTemplateViewSet, basename="email-template")
router.register("webhooks/subscriptions", WebhookSubscriptionViewSet, basename="webhook-subscription")
router.register("webhooks/logs", WebhookDeliveryLogViewSet, basename="webhook-log")
router.register("email-accounts", EmailAccountViewSet, basename="email-account")
router.register("email-messages", EmailMessageViewSet, basename="email-message")
router.register("calendar-accounts", CalendarAccountViewSet, basename="calendar-account")
router.register("booking-links", BookingLinkViewSet, basename="booking-link")
router.register("campaigns", CampaignViewSet, basename="campaign")
router.register("tickets", TicketViewSet, basename="ticket")
router.register("orders", OrderViewSet, basename="order")
router.register("delivery-notes", DeliveryNoteViewSet, basename="delivery-note")
router.register("events", EventViewSet, basename="event")
router.register("notices", NoticeViewSet, basename="notice")
router.register("vendors", VendorViewSet, basename="vendor")
router.register("purchase-orders", PurchaseOrderViewSet, basename="purchase-order")
router.register("bills", BillViewSet, basename="bill")
router.register("income", IncomeViewSet, basename="income")
router.register(r'whatsapp-messages', WhatsAppMessageViewSet, basename='whatsapp-message')

tickets_router = routers.NestedDefaultRouter(router, "tickets", lookup="ticket")
tickets_router.register("comments", TicketCommentViewSet, basename="ticket-comments")

from .analytics_views import PremiumAnalyticsView, CrmCountsView, FinanceDashboardView
from .webhooks import WhatsAppWebhookView, MetaLeadAdsWebhookView

urlpatterns = [
    path('search/', GlobalSearchView.as_view(), name='global_search'),
    path('fx-rate/', ExchangeRateView.as_view(), name='fx_rate'),
    path('counts/', CrmCountsView.as_view(), name='crm_counts'),
    path('analytics/', PremiumAnalyticsView.as_view(), name='premium_analytics'),
    path('finance-dashboard/', FinanceDashboardView.as_view(), name='finance_dashboard'),
    path('emails/send/', EmailSendView.as_view(), name='email_send'),
    path('ai/assistant/', AIAssistantView.as_view(), name='ai_assistant'),
    path('ai-chat/', AIChatView.as_view(), name='ai-chat'),
    path('ai-email-draft/', AIEmailDraftView.as_view(), name='ai_email_draft'),
    path('book/<slug:slug>/', PublicBookingView.as_view(), name='public_booking'),
    path('webhooks/whatsapp/', WhatsAppWebhookView.as_view(), name='whatsapp_webhook'),
    path('webhooks/meta-leads/', MetaLeadAdsWebhookView.as_view(), name='meta_leads_webhook'),
    path('public/quote/<uuid:token>/', PublicQuoteView.as_view(), name='public_quote'),
    path('public/delivery-note/<uuid:token>/', PublicDeliveryNoteView.as_view(), name='public_delivery_note'),
    path('public/<str:doc_type>/<uuid:token>/pdf/', PublicDocumentPdfView.as_view(), name='public_document_pdf'),
    path('share/<str:doc_type>/<int:pk>/', DocumentShareView.as_view(), name='document_share'),
    path('public/invoice/<uuid:token>/', PublicInvoiceView.as_view(), name='public_invoice'),
    path('public/invoice/<uuid:token>/pay/', PublicInvoicePayView.as_view(), name='public_invoice_pay'),
    path('public/invoice/<uuid:token>/verify-payment/', PublicInvoiceVerifyPaymentView.as_view(), name='public_invoice_verify_payment'),
    path('public/invoice/<uuid:token>/paypal/pay/', PublicInvoicePaypalPayView.as_view(), name='public_invoice_paypal_pay'),
    path('public/invoice/<uuid:token>/paypal/verify-payment/', PublicInvoiceVerifyPaypalPaymentView.as_view(), name='public_invoice_paypal_verify_payment'),
    path('integrations/google/authorize/', GoogleOAuthURLView.as_view(), name='google_oauth_authorize'),
    path('integrations/google/callback/', GoogleOAuthCallbackView.as_view(), name='google_oauth_callback'),
    path('integrations/google/webhook/', GooglePubSubWebhookView.as_view(), name='google_pubsub_webhook'),
    path('integrations/facebook/authorize/', FacebookOAuthURLView.as_view(), name='facebook_oauth_authorize'),
    path('integrations/facebook/callback/', FacebookOAuthCallbackView.as_view(), name='facebook_oauth_callback'),
    path('integrations/facebook/connect-page/', FacebookConnectPageView.as_view(), name='facebook_connect_page'),
    path('integrations/facebook/disconnect/', FacebookDisconnectPageView.as_view(), name='facebook_disconnect_page'),
] + router.urls + tickets_router.urls
