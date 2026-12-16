from datetime import date, timedelta
from decimal import Decimal
import io
from unittest.mock import patch

from pypdf import PdfReader
import pytest
from rest_framework.test import APIClient

from accounts.models import User
from companies.models import Company, InvoiceSettings
from crm.models import Customer, Deal, Invoice, InvoiceLineItem
from notifications.tasks import process_invoice_reminders

TINY_PNG_DATA_URI = (
    "data:image/png;base64,"
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


def _extract_pdf_text(pdf_bytes: bytes) -> str:
    reader = PdfReader(io.BytesIO(pdf_bytes))
    return "\n".join((page.extract_text() or "") for page in reader.pages)


@pytest.fixture
def settings_env(db):
    company = Company.objects.create(
        name="BrandLumeo Marketing LLP",
        slug="brandlumeo-settings-test",
        status="active",
        currency="INR",
        tax_id="29AABCU9603R1ZM",
        tax_id_label="GSTIN",
    )
    user = User.objects.create_user(
        email="owner@settings.test",
        username="ownersettings",
        password="Passw0rd!x",
        company=company,
        role="owner",
    )
    settings_obj, _ = InvoiceSettings.objects.get_or_create(company=company)
    settings_obj.template_id = "template_1"
    settings_obj.company_tax_id = "29AABCU9603R1ZM"
    settings_obj.invoice_terms = "Net 15 Days Custom Term"
    settings_obj.invoice_other_information = "Custom Bank Instruction Note"
    settings_obj.save()

    customer = Customer.objects.create(
        company=company,
        name="Acme Retail Client",
        email="acme@client.test",
        phone="+91-9999900000",
        tax_id="27AABCA1234F1Z5",
        custom_data={
            "company_name": "Acme Holdings Pvt Ltd",
            "address": "100 MG Road, Bengaluru",
            "internal_crm_secret": "do_not_expose",
        },
    )
    deal = Deal.objects.create(
        company=company,
        title="Q4 Website Redesign",
        amount=Decimal("50000.00"),
        stage="proposal",
    )
    inv = Invoice.objects.create(
        company=company,
        customer=customer,
        deal=deal,
        invoice_number="BL-00042",
        issue_date=date(2026, 12, 1),
        due_date=date(2026, 12, 16),
        status=Invoice.Status.SENT,
        currency="INR",
        customer_tax_id="27AABCA1234F1Z5",
        terms="",
    )
    InvoiceLineItem.objects.create(
        invoice=inv,
        name="Brand Strategy",
        description="Complete positioning",
        hsn_sac_code="998314",
        quantity=1,
        unit_price=Decimal("10000.00"),
        tax_rate=Decimal("0.00"),
    )
    inv.calculate_totals()

    auth_client = APIClient()
    auth_client.force_authenticate(user=user)
    anon_client = APIClient()
    return {
        "company": company,
        "settings": settings_obj,
        "customer": customer,
        "deal": deal,
        "inv": inv,
        "auth_client": auth_client,
        "anon_client": anon_client,
    }


def test_serializer_mapping_and_public_payload_safety(settings_env):
    inv = settings_env["inv"]
    s = settings_env["settings"]
    s.show_sender_tax_number = True
    s.show_receiver_tax_number = True
    s.show_hsn_sac_code = True
    s.template_id = "template_3"
    s.save()

    res_auth = settings_env["auth_client"].get(f"/api/v1/crm/invoices/{inv.id}/")
    assert res_auth.status_code == 200
    comp_data = res_auth.data["company"]
    assert comp_data["invoice_template"] == "template3"
    assert comp_data["hsn_sac_code_show"] is True
    assert comp_data["show_hsn_sac_code"] is True
    assert comp_data["show_sender_tax_number"] is True
    assert comp_data["show_receiver_tax_number"] is True

    inv.signed_by_ip = "203.0.113.5"
    inv.save(update_fields=["signed_by_ip"])

    res_pub = settings_env["anon_client"].get(f"/api/v1/crm/public/invoice/{inv.public_token}/")
    assert res_pub.status_code == 200
    pub = res_pub.data
    assert "signed_by_ip" not in pub
    assert "quickbooks_sync_status" not in pub["settings"]
    assert "share_templates" not in pub["settings"]
    assert "send_reminder_before_days" not in pub["settings"]
    assert "send_reminder_after_days" not in pub["settings"]
    assert pub["settings"]["template_id"] == "template3"
    assert "internal_crm_secret" not in (pub["customer_details"].get("custom_data") or {})
    assert set(pub["deal_details"].keys()) == {"id", "title"}


def test_invoice_settings_toggles_pdf_and_public_api_off_on(settings_env):
    inv = settings_env["inv"]
    s = settings_env["settings"]
    auth_client = settings_env["auth_client"]
    anon_client = settings_env["anon_client"]

    # Turn ALL toggles OFF first
    s.show_project_on_invoice = False
    s.show_status_on_invoice = False
    s.show_sender_tax_number = False
    s.show_receiver_tax_number = False
    s.show_hsn_sac_code = False
    s.show_tax_calculation_message = False
    s.show_authorised_signatory = False
    s.authorised_signatory_signature = ""
    s.invoice_logo = ""
    s.show_client_name = False
    s.show_client_company_name = False
    s.show_client_email = False
    s.show_client_phone = False
    s.show_client_address = False
    s.save()

    pdf_off_res = auth_client.get(f"/api/v1/crm/invoices/{inv.id}/pdf/")
    assert pdf_off_res.status_code == 200
    pdf_off = _extract_pdf_text(pdf_off_res.content)

    # Numbering must not hardcode '#'
    assert "#BL-00042" not in pdf_off
    assert "BL-00042" in pdf_off

    assert "Q4 Website Redesign" not in pdf_off
    assert "Status:" not in pdf_off
    assert "29AABCU9603R1ZM" not in pdf_off
    assert "27AABCA1234F1Z5" not in pdf_off
    assert "HSN/SAC" not in pdf_off
    assert "998314" not in pdf_off
    assert "Tax is calculated based on applicable local rates." not in pdf_off
    assert "Authorised Signatory" not in pdf_off
    assert "Signature Image Placeholder" not in pdf_off
    assert "Acme Retail Client" not in pdf_off
    assert "Acme Holdings Pvt Ltd" not in pdf_off
    assert "acme@client.test" not in pdf_off
    assert "+91-9999900000" not in pdf_off
    assert "100 MG Road" not in pdf_off

    pub_off = anon_client.get(f"/api/v1/crm/public/invoice/{inv.public_token}/").data
    assert pub_off["deal_details"] is None
    assert pub_off["customer_tax_id"] == ""
    assert pub_off["settings"]["company_tax_id"] == ""
    assert pub_off["settings"]["show_status_on_invoice"] is False
    assert pub_off["settings"]["show_hsn_sac_code"] is False
    assert pub_off["settings"]["show_tax_calculation_message"] is False
    assert pub_off["settings"]["show_authorised_signatory"] is False
    assert "name" not in pub_off["customer_details"]
    assert "company_name" not in pub_off["customer_details"]
    assert "email" not in pub_off["customer_details"]
    assert "phone" not in pub_off["customer_details"]
    assert pub_off["customer_details"]["custom_data"] == {}

    # Turn ALL toggles ON (without signature image first -> placeholder must appear)
    s.show_project_on_invoice = True
    s.show_status_on_invoice = True
    s.show_sender_tax_number = True
    s.show_receiver_tax_number = True
    s.show_hsn_sac_code = True
    s.show_tax_calculation_message = True
    s.show_authorised_signatory = True
    s.authorised_signatory_signature = ""
    s.invoice_logo = TINY_PNG_DATA_URI
    s.show_client_name = True
    s.show_client_company_name = True
    s.show_client_email = True
    s.show_client_phone = True
    s.show_client_address = True
    s.save()

    pdf_on_placeholder = _extract_pdf_text(auth_client.get(f"/api/v1/crm/invoices/{inv.id}/pdf/").content)
    assert "Q4 Website Redesign" in pdf_on_placeholder
    assert "Status: SENT" in pdf_on_placeholder
    assert "29AABCU9603R1ZM" in pdf_on_placeholder
    assert "27AABCA1234F1Z5" in pdf_on_placeholder
    assert "HSN/SAC" in pdf_on_placeholder
    assert "998314" in pdf_on_placeholder
    assert "Tax is calculated based on applicable local rates." in pdf_on_placeholder
    assert "[Signature Image Placeholder]" in pdf_on_placeholder
    assert "Authorised Signatory" in pdf_on_placeholder
    assert "Acme Retail Client" in pdf_on_placeholder
    assert "Acme Holdings Pvt Ltd" in pdf_on_placeholder
    assert "acme@client.test" in pdf_on_placeholder
    assert "+91-9999900000" in pdf_on_placeholder
    assert "100 MG Road" in pdf_on_placeholder

    # Now upload an actual signature image -> placeholder disappears, real image renders
    s.authorised_signatory_signature = TINY_PNG_DATA_URI
    s.save()
    pdf_on_signed = _extract_pdf_text(auth_client.get(f"/api/v1/crm/invoices/{inv.id}/pdf/").content)
    assert "[Signature Image Placeholder]" not in pdf_on_signed
    assert "Authorised Signatory" in pdf_on_signed

    pub_on = anon_client.get(f"/api/v1/crm/public/invoice/{inv.public_token}/").data
    assert pub_on["deal_details"]["title"] == "Q4 Website Redesign"
    assert pub_on["customer_tax_id"] == "27AABCA1234F1Z5"
    assert pub_on["settings"]["company_tax_id"] == "29AABCU9603R1ZM"
    assert pub_on["settings"]["show_status_on_invoice"] is True
    assert pub_on["settings"]["show_hsn_sac_code"] is True
    assert pub_on["settings"]["show_tax_calculation_message"] is True
    assert pub_on["settings"]["show_authorised_signatory"] is True
    assert pub_on["settings"]["authorised_signatory_signature"] == TINY_PNG_DATA_URI
    assert pub_on["settings"]["invoice_logo"] == TINY_PNG_DATA_URI
    assert pub_on["customer_details"]["name"] == "Acme Retail Client"
    assert pub_on["customer_details"]["company_name"] == "Acme Holdings Pvt Ltd"
    assert pub_on["customer_details"]["email"] == "acme@client.test"
    assert pub_on["customer_details"]["phone"] == "+91-9999900000"
    assert pub_on["customer_details"]["custom_data"]["address"] == "100 MG Road, Bengaluru"

    # All 5 templates render cleanly in PDF generation
    for tpl_id in ("template1", "template2", "template3", "template4", "template5"):
        s.template_id = tpl_id
        s.save()
        tpl_pdf = auth_client.get(f"/api/v1/crm/invoices/{inv.id}/pdf/")
        assert tpl_pdf.status_code == 200
        assert tpl_pdf.content.startswith(b"%PDF")


def test_process_invoice_reminders_restored_and_filters_statuses(db):
    company = Company.objects.create(name="Remind Co", slug="remind-co", status="active", currency="INR")
    settings_obj, _ = InvoiceSettings.objects.get_or_create(company=company)
    settings_obj.send_reminder_before_days = 2
    settings_obj.send_reminder_after_days = 3
    settings_obj.save()

    cust = Customer.objects.create(company=company, name="Remind Cust", email="remind@cust.test")
    today = date(2026, 12, 16)

    inv_before = Invoice.objects.create(
        company=company, customer=cust, invoice_number="REM-1",
        issue_date=today - timedelta(days=5), due_date=today + timedelta(days=2),
        status=Invoice.Status.SENT, currency="INR",
    )
    inv_after = Invoice.objects.create(
        company=company, customer=cust, invoice_number="REM-2",
        issue_date=today - timedelta(days=10), due_date=today - timedelta(days=3),
        status=Invoice.Status.PARTIALLY_PAID, currency="INR",
    )
    Invoice.objects.create(
        company=company, customer=cust, invoice_number="REM-PAID",
        issue_date=today - timedelta(days=10), due_date=today - timedelta(days=3),
        status=Invoice.Status.PAID, currency="INR",
    )
    Invoice.objects.create(
        company=company, customer=cust, invoice_number="REM-DRAFT",
        issue_date=today - timedelta(days=5), due_date=today + timedelta(days=2),
        status=Invoice.Status.DRAFT, currency="INR",
    )

    with patch("django.utils.timezone.localdate", return_value=today), patch(
        "notifications.tasks.send_invoice_email.delay"
    ) as mock_delay:
        result = process_invoice_reminders()

    assert result == {"reminders_sent": 2}
    queued_ids = [call.args[0] for call in mock_delay.call_args_list]
    assert set(queued_ids) == {inv_before.id, inv_after.id}

