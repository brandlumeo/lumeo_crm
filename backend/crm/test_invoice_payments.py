from decimal import Decimal
import pytest
from rest_framework.test import APIClient

from accounts.models import User
from companies.models import Company
from crm.models import Customer, Invoice, InvoiceLineItem


@pytest.fixture
def inv_pay_env(db):
    c1 = Company.objects.create(name="BrandLumeo LLP", slug="brandlumeo-pay-test", status="active", currency="INR")
    c2 = Company.objects.create(name="Other Co", slug="other-pay-test", status="active", currency="INR")
    u1 = User.objects.create_user(email="u1@pay.test", username="u1pay", password="Passw0rd!x", company=c1, role="owner")
    u2 = User.objects.create_user(email="u2@pay.test", username="u2pay", password="Passw0rd!x", company=c2, role="owner")
    cust = Customer.objects.create(company=c1, name="Best Flowers", email="bf@test.local")

    inv = Invoice.objects.create(
        company=c1,
        customer=cust,
        invoice_number="ED/CL/INV/0000179",
        issue_date="2026-10-02",
        status=Invoice.Status.SENT,
        currency="INR",
    )
    InvoiceLineItem.objects.create(invoice=inv, name="Logo & Brand Kit", quantity=1, unit_price=Decimal("0.00"))
    InvoiceLineItem.objects.create(invoice=inv, name="Website Full Customization", quantity=1, unit_price=Decimal("54000.00"))
    InvoiceLineItem.objects.create(invoice=inv, name="SEO Setup - 3 Months", quantity=1, unit_price=Decimal("18000.00"))
    inv.calculate_totals()

    client1 = APIClient()
    client1.force_authenticate(user=u1)
    client2 = APIClient()
    client2.force_authenticate(user=u2)
    return {"inv": inv, "client1": client1, "client2": client2}


def test_invoice_payment_add_edit_delete_and_isolation(inv_pay_env):
    inv = inv_pay_env["inv"]
    c1 = inv_pay_env["client1"]
    c2 = inv_pay_env["client2"]

    assert inv.total == Decimal("72000.00")

    # 1. Add backdated partial payment
    res = c1.post(
        f"/api/v1/crm/invoices/{inv.id}/add_payment/",
        {
            "amount": 30000,
            "payment_date": "2026-10-05",
            "payment_method": "Bank Transfer",
            "transaction_id": "NEFT-101",
        },
        format="json",
    )
    assert res.status_code == 200, res.data
    assert res.data["status"] == "partially_paid"
    assert Decimal(res.data["amount_paid"]) == Decimal("30000.00")
    assert Decimal(res.data["amount_due"]) == Decimal("42000.00")
    assert len(res.data["payments"]) == 1
    pay = res.data["payments"][0]
    assert pay["payment_date"] == "2026-10-05"
    assert pay["transaction_id"] == "NEFT-101"

    # 2. Cross-company user cannot edit or delete
    assert c2.patch(f"/api/v1/crm/invoices/{inv.id}/payments/{pay['id']}/", {"amount": 100}, format="json").status_code == 404
    assert c2.delete(f"/api/v1/crm/invoices/{inv.id}/payments/{pay['id']}/").status_code == 404

    # 3. Validation guards
    bad_amt = c1.patch(f"/api/v1/crm/invoices/{inv.id}/payments/{pay['id']}/", {"amount": 0}, format="json")
    assert bad_amt.status_code == 400
    bad_date = c1.patch(f"/api/v1/crm/invoices/{inv.id}/payments/{pay['id']}/", {"payment_date": "not-a-date"}, format="json")
    assert bad_date.status_code == 400

    # 4. Edit to full amount -> status transitions to paid
    res_full = c1.patch(
        f"/api/v1/crm/invoices/{inv.id}/payments/{pay['id']}/",
        {
            "amount": 72000,
            "payment_date": "2026-10-12",
            "payment_method": "UPI",
            "transaction_id": "UTR-999",
        },
        format="json",
    )
    assert res_full.status_code == 200, res_full.data
    assert res_full.data["status"] == "paid"
    assert Decimal(res_full.data["amount_due"]) == Decimal("0.00")
    assert res_full.data["payments"][0]["payment_method"] == "UPI"
    assert res_full.data["payments"][0]["payment_date"] == "2026-10-12"
    assert res_full.data["payments"][0]["transaction_id"] == "UTR-999"

    # 5. Edit back down to 30000 -> status reverts to partially_paid
    res_down = c1.patch(
        f"/api/v1/crm/invoices/{inv.id}/payments/{pay['id']}/",
        {"amount": 30000},
        format="json",
    )
    assert res_down.status_code == 200, res_down.data
    assert res_down.data["status"] == "partially_paid"
    assert Decimal(res_down.data["amount_paid"]) == Decimal("30000.00")
    assert Decimal(res_down.data["amount_due"]) == Decimal("42000.00")

    # Finance dashboard pending_receivables must reflect net due (42,000), not full total (72,000)
    fin = c1.get("/api/v1/crm/finance-dashboard/", {"year": 2026, "month": 10})
    assert fin.status_code == 200, fin.data
    assert fin.data["kpis"]["pending_receivables"] == pytest.approx(42000.0)

    # 6. Delete payment -> status reverts to sent, paid = 0
    res_del = c1.delete(f"/api/v1/crm/invoices/{inv.id}/payments/{pay['id']}/")
    assert res_del.status_code == 200, res_del.data
    assert res_del.data["status"] == "sent"
    assert Decimal(res_del.data["amount_paid"]) == Decimal("0.00")
    assert Decimal(res_del.data["amount_due"]) == Decimal("72000.00")
    assert res_del.data["payments"] == []


def test_flexible_pagination_page_size_and_limit(db):
    c1 = Company.objects.create(name="Paging Co", slug="paging-co", status="active")
    u1 = User.objects.create_user(email="u@paging.test", username="upaging", password="Passw0rd!x", company=c1, role="owner")
    cust = Customer.objects.create(company=c1, name="Client P")
    for i in range(25):
        Invoice.objects.create(company=c1, customer=cust, invoice_number=f"INV-P-{i+1:03d}")

    api = APIClient()
    api.force_authenticate(user=u1)

    default_res = api.get("/api/v1/crm/invoices/")
    assert default_res.status_code == 200
    assert default_res.data["count"] == 25
    assert len(default_res.data["results"]) == 20

    ps_res = api.get("/api/v1/crm/invoices/", {"page_size": 500})
    assert ps_res.status_code == 200
    assert len(ps_res.data["results"]) == 25

    lim_res = api.get("/api/v1/crm/invoices/", {"limit": 100})
    assert lim_res.status_code == 200
    assert len(lim_res.data["results"]) == 25

