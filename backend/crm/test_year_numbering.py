from datetime import date
from decimal import Decimal
import pytest
from rest_framework.test import APIClient

from accounts.models import User
from companies.models import Company, InvoiceSettings
from crm.models import Customer, Invoice, Quote
from crm.numbering import next_available_document_number


@pytest.fixture
def numbering_env(db):
    bl = Company.objects.create(
        name="BRANDLUMEO MARKETING LLP",
        slug="brandlumeo-num-test",
        status="active",
        currency="INR",
    )
    bl_settings, _ = InvoiceSettings.objects.get_or_create(company=bl)
    bl_settings.invoice_prefix = "INV-{YYYY}"
    bl_settings.invoice_separator = ""
    bl_settings.invoice_digits = 4
    bl_settings.estimate_prefix = "QUO-{YYYY}"
    bl_settings.estimate_separator = ""
    bl_settings.estimate_digits = 4
    bl_settings.save()

    other = Company.objects.create(
        name="Other Tenant Co",
        slug="other-num-test",
        status="active",
        currency="USD",
    )
    InvoiceSettings.objects.get_or_create(company=other)

    bl_user = User.objects.create_user(
        email="owner@blnum.test", username="ownerblnum", password="Passw0rd!x", company=bl, role="owner"
    )
    other_user = User.objects.create_user(
        email="owner@othernum.test", username="ownerothernum", password="Passw0rd!x", company=other, role="owner"
    )
    cust_bl = Customer.objects.create(company=bl, name="Best Flowers", email="bf@bl.test")
    cust_other = Customer.objects.create(company=other, name="Other Client", email="oc@other.test")

    # Legacy records must remain untouched and must NOT push 2026 numbering past 0001
    legacy_inv1 = Invoice.objects.create(company=bl, customer=cust_bl, invoice_number="ED/CL/INV/0000179")
    legacy_inv2 = Invoice.objects.create(company=bl, customer=cust_bl, invoice_number="INV 202600184")
    legacy_q = Quote.objects.create(company=bl, customer=cust_bl, quote_number="EST-00010", title="Legacy Quote")

    c_bl = APIClient()
    c_bl.force_authenticate(user=bl_user)
    c_other = APIClient()
    c_other.force_authenticate(user=other_user)
    return {
        "bl": bl,
        "other": other,
        "cust_bl": cust_bl,
        "cust_other": cust_other,
        "legacy_inv1": legacy_inv1,
        "legacy_inv2": legacy_inv2,
        "legacy_q": legacy_q,
        "c_bl": c_bl,
        "c_other": c_other,
    }


def test_brandlumeo_year_format_auto_load_dedup_and_legacy_untouched(numbering_env):
    c_bl = numbering_env["c_bl"]
    c_other = numbering_env["c_other"]
    cust_bl = numbering_env["cust_bl"]
    cust_other = numbering_env["cust_other"]
    year_str = f"{date.today().year:04d}"

    # 1. Next number starts at <PREFIX>-<YEAR>0001 even though legacy rows exist
    r_inv_next = c_bl.get("/api/v1/crm/invoices/next-number/")
    assert r_inv_next.status_code == 200
    assert r_inv_next.data["next_number"] == f"INV-{year_str}0001"

    r_q_next = c_bl.get("/api/v1/crm/quotes/next-number/")
    assert r_q_next.status_code == 200
    assert r_q_next.data["next_number"] == f"QUO-{year_str}0001"

    # 2. Other tenant retains its own default format
    assert c_other.get("/api/v1/crm/invoices/next-number/").data["next_number"] == "INV-00001"
    assert c_other.get("/api/v1/crm/quotes/next-number/").data["next_number"] == "EST-00001"

    # 3. Create auto-numbered invoice & pre-existing lowercase collision -> next skips duplicate
    items = [{"name": "Retainer", "quantity": 1, "unit_price": "1000.00"}]
    r_i1 = c_bl.post("/api/v1/crm/invoices/", {"customer": cust_bl.id, "items": items}, format="json")
    assert r_i1.status_code == 201
    assert r_i1.data["invoice_number"] == f"INV-{year_str}0001"

    # Pre-create #0002 with different case manually; auto-next must skip to #0003
    Invoice.objects.create(company=numbering_env["bl"], customer=cust_bl, invoice_number=f"inv-{year_str}0002")
    assert c_bl.get("/api/v1/crm/invoices/next-number/").data["next_number"] == f"INV-{year_str}0003"

    # Duplicate manual invoice creation must be blocked
    r_i_dup = c_bl.post(
        "/api/v1/crm/invoices/",
        {"customer": cust_bl.id, "invoice_number": f"inv-{year_str}0001", "items": items},
        format="json",
    )
    assert r_i_dup.status_code == 400
    assert "invoice_number" in r_i_dup.data

    # 4. Quote creation with auto-number, duplicate check-number, skip & block
    q_items = [{"name": "Scope", "quantity": 1, "unit_price": "5000.00"}]
    r_q1 = c_bl.post(
        "/api/v1/crm/quotes/",
        {"customer": cust_bl.id, "title": "Q1", "items": q_items},
        format="json",
    )
    assert r_q1.status_code == 201
    assert r_q1.data["quote_number"] == f"QUO-{year_str}0001"

    chk_dup = c_bl.get("/api/v1/crm/quotes/check-number/", {"quote_number": f"quo-{year_str}0001"})
    assert chk_dup.status_code == 200
    assert chk_dup.data["available"] is False

    # Even if another company somehow holds QUO-<YEAR>0002, global check skips to 0003
    Quote.objects.create(company=numbering_env["other"], customer=cust_other, quote_number=f"quo-{year_str}0002", title="Other")
    assert c_bl.get("/api/v1/crm/quotes/next-number/").data["next_number"] == f"QUO-{year_str}0003"

    r_q_dup = c_bl.post(
        "/api/v1/crm/quotes/",
        {"customer": cust_bl.id, "quote_number": f"QUO-{year_str}0001", "title": "Dup", "items": q_items},
        format="json",
    )
    assert r_q_dup.status_code == 400
    assert "quote_number" in r_q_dup.data

    # 5. Year rollover verification
    assert next_available_document_number(numbering_env["bl"], "invoice", target_date=date(2027, 1, 5)) == "INV-20270001"
    assert next_available_document_number(numbering_env["bl"], "quote", target_date=date(2027, 1, 5)) == "QUO-20270001"

    # 6. Legacy document names remain completely unchanged
    numbering_env["legacy_inv1"].refresh_from_db()
    numbering_env["legacy_inv2"].refresh_from_db()
    numbering_env["legacy_q"].refresh_from_db()
    assert numbering_env["legacy_inv1"].invoice_number == "ED/CL/INV/0000179"
    assert numbering_env["legacy_inv2"].invoice_number == "INV 202600184"
    assert numbering_env["legacy_q"].quote_number == "EST-00010"

