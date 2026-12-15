import pytest
from rest_framework.test import APIClient

from accounts.models import User
from companies.models import Company
from crm.models import Customer, DeliveryNote, Invoice, InvoiceLineItem, Order, OrderItem, Quote, QuoteLineItem


@pytest.fixture
def dn_env(db):
    c1 = Company.objects.create(name="Alpha Trading LLC", slug="alpha-trading", status="active")
    c2 = Company.objects.create(name="Beta Traders", slug="beta-traders", status="active")
    u1 = User.objects.create_user(email="u1@alpha.test", username="u1alpha", password="Passw0rd!x", company=c1, role="owner")
    u2 = User.objects.create_user(email="u2@beta.test", username="u2beta", password="Passw0rd!x", company=c2, role="owner")
    cust = Customer.objects.create(
        company=c1,
        name="Otoman Buyer",
        email="buyer@otoman.test",
        phone="9876543210",
        custom_data={"address": "Warehouse 4, Industrial Area"},
    )
    client1 = APIClient()
    client1.force_authenticate(user=u1)
    client2 = APIClient()
    client2.force_authenticate(user=u2)
    return {"c1": c1, "c2": c2, "cust": cust, "client1": client1, "client2": client2}


def test_delivery_note_crud_numbering_and_isolation(dn_env):
    c1, c2 = dn_env["client1"], dn_env["client2"]
    res = c1.post(
        "/api/v1/crm/delivery-notes/",
        {
            "customer": dn_env["cust"].id,
            "reference_number": "PO-900",
            "delivery_date": "2026-12-15",
            "driver_name": "Ramesh",
            "items": [{"name": "LED Monitor", "quantity": 4, "unit": "pcs", "remarks": "2 boxes"}],
        },
        format="json",
    )
    assert res.status_code == 201, res.data
    assert res.data["delivery_note_number"] == "DN-00001"
    assert res.data["delivery_address"] == "Warehouse 4, Industrial Area"
    assert len(res.data["items"]) == 1

    # Duplicate number rejected within same company
    dup = c1.post(
        "/api/v1/crm/delivery-notes/",
        {
            "delivery_note_number": "dn-00001",
            "customer_name": "Someone",
            "items": [{"name": "Cable", "quantity": 1}],
        },
        format="json",
    )
    assert dup.status_code == 400
    assert c1.get("/api/v1/crm/delivery-notes/check-number/", {"number": "DN-00001"}).data["exists"] is True

    # Same number allowed in another company, and cross-company read is isolated
    other = c2.post(
        "/api/v1/crm/delivery-notes/",
        {
            "delivery_note_number": "DN-00001",
            "customer_name": "Beta Cust",
            "items": [{"name": "Switch", "quantity": 2}],
        },
        format="json",
    )
    assert other.status_code == 201
    assert c2.get(f"/api/v1/crm/delivery-notes/{res.data['id']}/").status_code == 404


def test_delivery_note_from_invoice_quote_order_and_public_sign(dn_env):
    comp, cust, c1 = dn_env["c1"], dn_env["cust"], dn_env["client1"]

    inv = Invoice.objects.create(company=comp, customer=cust, invoice_number="INV-1001")
    InvoiceLineItem.objects.create(invoice=inv, name="Router Pro", description="Dual band", quantity=3, unit="pcs", unit_price=5000)

    quote = Quote.objects.create(company=comp, customer=cust, quote_number="EST-2002", title="Network Setup", content="Specs")
    QuoteLineItem.objects.create(quote=quote, name="Cat6 Cable", quantity=2, unit="box", unit_price=1200)

    order = Order.objects.create(company=comp, customer=cust, order_number="ORD-3003")
    OrderItem.objects.create(order=order, name="Patch Panel", quantity=5, unit_price=900)

    r_inv = c1.post("/api/v1/crm/delivery-notes/from-source/", {"source_type": "invoice", "source_id": inv.id}, format="json")
    assert r_inv.status_code == 201, r_inv.data
    assert r_inv.data["reference_number"] == "INV-1001"
    assert r_inv.data["source_info"]["type"] == "invoice"
    assert r_inv.data["items"][0]["name"] == "Router Pro"

    r_q = c1.post("/api/v1/crm/delivery-notes/from-source/", {"source_type": "quote", "source_id": quote.id}, format="json")
    assert r_q.status_code == 201
    assert r_q.data["reference_number"] == "EST-2002"

    r_o = c1.post("/api/v1/crm/delivery-notes/from-source/", {"source_type": "order", "source_id": order.id}, format="json")
    assert r_o.status_code == 201
    assert r_o.data["reference_number"] == "ORD-3003"

    # Public fetch & receiver signature
    anon = APIClient()
    token = r_inv.data["public_token"]
    pub_get = anon.get(f"/api/v1/crm/public/delivery-note/{token}/")
    assert pub_get.status_code == 200
    assert pub_get.data["delivery_note_number"] == r_inv.data["delivery_note_number"]

    pub_sign = anon.post(
        f"/api/v1/crm/public/delivery-note/{token}/",
        {"received_by_name": "Arjun Storekeeper", "receiver_signature": "data:image/png;base64,AAA"},
        format="json",
    )
    assert pub_sign.status_code == 200
    dn = DeliveryNote.objects.get(pk=r_inv.data["id"])
    assert dn.status == DeliveryNote.Status.DELIVERED
    assert dn.received_by_name == "Arjun Storekeeper"

