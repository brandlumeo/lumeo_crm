import io
from datetime import date
from decimal import Decimal

import openpyxl
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from accounts.models import User
from attendance.models import ExpenseClaim
from companies.models import Company
from crm.models import Customer, Invoice, Quote


def _build_sale_workbook():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Sale Report"
    ws.append(["Generated on Dec 15, 2026"])
    ws.append([])
    ws.append([""] * 15 + ["Banks"])
    ws.append([
        "Date", "Order No", "Invoice No", "Party Name", "GSTIN", "Party Phone No.",
        "Transaction Type", "Total Amount", "Payment Type", "Received/Paid Amount",
        "Balance Due", "Due Date", "Status", "Description",
    ])
    # Exact item sum mismatch test (20,000 vs 25,998 in Item Details)
    ws.append(["09/02/2026", "", "ED/CL/INV/0000101", "OTOMATION MAX ELECTRONICS TRADING L.L.C", "", "7994457565", "Sale", 20000, "Cash", 20000, 0, "", "Paid", ""])
    # Partially paid invoice
    ws.append(["21/04/2026", "", "ED/CL/INV/0000118", "EDUFIX LEARNING", "", "7034287049", "Sale", 3900, "EYETRACK SOLUTIONS PRIVATE LIMITED", 3000, 900, "21/04/2026", "Overdue 238 Days", ""])
    # Exact match existing CRM invoice -> skipped
    ws.append(["04/12/2026", "", "ED/CL/INV/0000183", "FABRIC FASHION&KOHIMOOR SALOON", "", "971553347228", "Sale", 49999, "BRANDLUMEO MARKETING LLP", 22500, 27499, "04/12/2026", "Overdue", ""])

    items_ws = wb.create_sheet("Item Details")
    items_ws.append(["Generated on Dec 15, 2026"])
    items_ws.append([])
    items_ws.append(["Date", "Invoice No./Txn No.", "Party Name", "Item Name", "Item Code", "Category", "Description", "Challan/Order No.", "Quantity", "Unit", "UnitPrice", "Tax Percent", "Tax", "Transaction Type", "Amount"])
    items_ws.append([])
    items_ws.append(["09/02/2026", "ED/CL/INV/0000101", "OTOMATION MAX ELECTRONICS TRADING L.L.C", "LOGO & SETUP", "", "", "", "", 1, "", 5999, 0, 0, "Sale", 5999])
    items_ws.append(["09/02/2026", "ED/CL/INV/0000101", "OTOMATION MAX ELECTRONICS TRADING L.L.C", "WEB & 1YR AMC", "", "", "", "", 1, "", 19999, 0, 0, "Sale", 19999])
    items_ws.append(["21/04/2026", "ED/CL/INV/0000118", "EDUFIX LEARNING", "SMM 1 Month", "", "", "", "", 1, "Nos", 3000, 0, 0, "Sale", 3000])
    items_ws.append(["21/04/2026", "ED/CL/INV/0000118", "EDUFIX LEARNING", "SMM 9 Days", "", "", "", "", 1, "Nos", 900, 0, 0, "Sale", 900])

    buf = io.BytesIO()
    wb.save(buf)
    return SimpleUploadedFile("SaleReport.xlsx", buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


def _build_custom_workbook():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Custom Report"
    ws.append(["Generated on Dec 15, 2026"])
    ws.append([])
    ws.append(["Date", "Reference No", "Party Name", "Category Name", "Type", "Total", "Payment Type", "Paid", "Received", "Balance", "Due Date", "Status", "Description"])
    ws.append([])
    ws.append(["05/01/2026", "CL-ED/EST/00101", "SKYLIGHT STUDIO", "", "Estimate", 10500, "", "", "", "", "", "", ""])
    ws.append(["04/12/2026", "1", "FABRIC FASHION&KOHIMOOR SALOON", "", "Proforma Invoice", 22500, "", "", "", 22500, "", "", ""])
    ws.append(["04/12/2026", "1066", "FABRIC FASHION&KOHIMOOR SALOON", "", "Payment-In", 22500, "BRANDLUMEO MARKETING LLP", "", 22500, "", "", "Unused", ""])
    # Same Sale repeated from SaleReport -> merged without duplicating
    ws.append(["21/04/2026", "ED/CL/INV/0000118", "EDUFIX LEARNING", "", "Sale", 3900, "EYETRACK SOLUTIONS PRIVATE LIMITED", "", 3000, 900, "21/04/2026", "Overdue", ""])
    # Exact duplicate expense row in file
    ws.append(["26/07/2026", "EX-BL-2026-07-57", "", "AD PAYMENT", "Expense", 500, "AFTHAB", 500, "", 0, "", "Paid", ""])
    ws.append(["27/07/2026", "EX-BL-2026-07-57", "", "AD PAYMENT", "Expense", 500, "AFTHAB", 500, "", 0, "", "Paid", ""])  # different date -> kept
    ws.append(["27/07/2026", "EX-BL-2026-07-57", "", "AD PAYMENT", "Expense", 500, "AFTHAB", 500, "", 0, "", "Paid", ""])  # exact dup of previous row -> skipped
    # Distinct salaries sharing ref no on same date -> both kept
    ws.append(["30/09/2026", "EX-BL-2026-09-36", "", "salary", "Expense", 7401, "NOT PAID", 7401, "", 0, "", "Paid", ""])
    ws.append(["30/09/2026", "EX-BL-2026-09-36", "", "salary", "Expense", 1002, "NOT PAID", 1002, "", 0, "", "Paid", ""])

    items_ws = wb.create_sheet("Item Details")
    items_ws.append(["Generated on Dec 15, 2026"])
    items_ws.append([])
    items_ws.append(["Date", "Invoice No./Txn No.", "Party Name", "Item Name", "Item Code", "Category", "Description", "Challan/Order No.", "Quantity", "Unit", "UnitPrice", "Tax Percent", "Tax", "Transaction Type", "Amount"])
    items_ws.append([])
    items_ws.append(["05/01/2026", "CL-ED/EST/00101", "SKYLIGHT STUDIO", "VIDEO PACKAGE", "", "", "", "", 1, "Nos", 10500, 0, 0, "Estimate", 10500])
    items_ws.append(["26/07/2026", "EX-BL-2026-07-57", "", "AD PAYMENT FOR BRANDLUMEO", "", "", "", "", 1, "", 500, 0, 0, "Expense", 500])
    items_ws.append(["27/07/2026", "EX-BL-2026-07-57", "", "AD PAYMENT FOR BRANDLUMEO", "", "", "", "", 1, "", 500, 0, 0, "Expense", 500])
    items_ws.append(["30/09/2026", "EX-BL-2026-09-36", "", "SALARY FOR SHAMIL", "", "", "", "", 1, "", 7401, 0, 0, "Expense", 7401])
    items_ws.append(["30/09/2026", "EX-BL-2026-09-36", "", "salary for shaheema", "", "", "", "", 1, "", 1002, 0, 0, "Expense", 1002])

    buf = io.BytesIO()
    wb.save(buf)
    return SimpleUploadedFile("CustomReport.xlsx", buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


def test_vyapar_preview_commit_and_deduplication(db):
    root = User.objects.create_superuser(email="root@lumeo.test", username="root", password="Passw0rd!x")
    bl = Company.objects.create(name="BRANDLUMEO MARKETING LLP", slug="brandlumeo", currency="INR", status="active")
    other = Company.objects.create(name="Other Co", slug="other-co", currency="INR", status="active")
    afthab = User.objects.create_user(email="afthab@bl.test", username="afthab", first_name="Afthab", password="Passw0rd!x", company=bl, role="staff")

    # Pre-existing customer + existing invoice ED/CL/INV/0000183 inside BrandLumeo
    cust_existing = Customer.objects.create(company=bl, name="FABRIC FASHION&KOHIMOOR SALOON", email="", phone="971553347228")
    Invoice.objects.create(company=bl, customer=cust_existing, invoice_number="ED/CL/INV/0000183", total=49999)

    non_super = APIClient()
    non_super.force_authenticate(user=afthab)
    assert non_super.post(f"/api/v1/saas/tenants/{bl.id}/data-import/", {"files": [_build_sale_workbook()]}).status_code == 403

    sa = APIClient()
    sa.force_authenticate(user=root)

    # Preview with both files combined
    prev = sa.post(
        f"/api/v1/saas/tenants/{bl.id}/data-import/",
        {"mode": "preview", "files": [_build_sale_workbook(), _build_custom_workbook()]},
    )
    assert prev.status_code == 200, prev.data
    assert prev.data["summary"]["invoices_to_import"] == 2  # 101 and 118 (183 skipped as already in CRM)
    assert prev.data["summary"]["quotes_to_import"] == 1
    assert prev.data["summary"]["expenses_to_import"] == 4  # 26/07, 27/07 once, and 2 distinct salaries on 30/09
    assert prev.data["summary"]["duplicates_skipped"] == 2  # ED/CL/INV/0000183 + duplicate 27/07 row

    # Commit
    commit = sa.post(
        f"/api/v1/saas/tenants/{bl.id}/data-import/",
        {"mode": "commit", "files": [_build_sale_workbook(), _build_custom_workbook()]},
    )
    assert commit.status_code == 201, commit.data
    assert commit.data["imported"]["invoices"] == 2
    assert commit.data["imported"]["quotes"] == 1
    assert commit.data["imported"]["expenses"] == 4

    # Historical issue_date & adjustment line preserved
    inv101 = Invoice.objects.get(company=bl, invoice_number="ED/CL/INV/0000101")
    assert inv101.issue_date == date(2026, 2, 9)
    assert inv101.total == Decimal("20000.00")
    assert inv101.amount_paid == Decimal("20000.00")

    inv118 = Invoice.objects.get(company=bl, invoice_number="ED/CL/INV/0000118")
    assert inv118.status == Invoice.Status.PARTIALLY_PAID
    assert inv118.amount_due == Decimal("900.00")

    # Employee spender attribution
    exp_afthab = ExpenseClaim.objects.filter(company=bl, user=afthab)
    assert exp_afthab.count() == 2

    # Other company untouched
    assert Invoice.objects.filter(company=other).count() == 0
    assert ExpenseClaim.objects.filter(company=other).count() == 0

    # Re-uploading same files adds ZERO duplicates
    reupload = sa.post(
        f"/api/v1/saas/tenants/{bl.id}/data-import/",
        {"mode": "commit", "files": [_build_sale_workbook(), _build_custom_workbook()]},
    )
    assert reupload.status_code == 201
    assert reupload.data["imported"]["invoices"] == 0
    assert reupload.data["imported"]["quotes"] == 0
    assert reupload.data["imported"]["expenses"] == 0


def _build_standalone_expense_workbook():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Expense Report"
    ws.append(["Date", "Invoice No", "Party Name", "GSTIN", "Category Name", "Payment Type", "Total Amount", "Received/Paid Amount", "Balance Due", "Due Date", "Status", "Description"])
    # Duplicate of row already imported from CustomReport -> should skip cleanly
    ws.append(["26/07/2026", "EX-BL-2026-07-57", "", "", "AD PAYMENT", "AFTHAB", 500, 500, 0, "", "Paid", ""])
    # Recycled Invoice No on a NEW date -> must NOT be falsely skipped
    ws.append(["28/07/2026", "EX-BL-2026-07-57", "", "", "MINERAL WATER", "AFTHAB", 140, 140, 0, "", "Paid", ""])
    # Brand new standalone expense with Order No. match in Item Details + leading space + decimal paise
    ws.append(["26/04/2026", " EX-BL-2026-04-15", "", "", "MARKETING EXPENCE", "AFTHAB", 1964.33, 1964.33, 0, "", "Paid", ""])
    # Salary row sharing invoice no
    ws.append(["30/09/2026", "EX-BL-2026-09-36", "", "", "salary", "NOT PAID", 7401, 7401, 0, "", "Paid", ""])  # dup of DB
    # Export summary footer row ("Total" in Payment Type column) -> must be skipped!
    ws.append(["", "", "", "", "", "Total", 795277, "", "", "", "", ""])

    items_ws = wb.create_sheet("Item Details")
    items_ws.append(["Date", "Order No.", "Party Name", "Category Name", "Item Name", "Description", "Quantity", "UnitPrice", "Tax Percent", "Tax", "Amount"])
    items_ws.append([])
    items_ws.append(["26/07/2026", "EX-BL-2026-07-57", "", "AD PAYMENT", "AD PAYMENT FOR BRANDLUMEO", "", 1, 500, 0, 0, 500])
    items_ws.append(["28/07/2026", "EX-BL-2026-07-57", "", "MINERAL WATER", "BOUGHT WATER", "MINERAL WATER", 2, 70, 0, 0, 140])
    items_ws.append(["26/04/2026", "EX-BL-2026-04-15", "", "MARKETING EXPENCE", "PAID FOR AI CLAUDE SUBSCRIPTION", "", 1, 1964.33, 0, 0, 1964.33])
    items_ws.append(["30/09/2026", "EX-BL-2026-09-36", "", "salary", "SALARY FOR SHAMIL", "", 1, 7401, 0, 0, 7401])

    buf = io.BytesIO()
    wb.save(buf)
    return SimpleUploadedFile("ExpenseReport.xlsx", buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


def test_standalone_expense_report_and_cross_file_dedup(db):
    root = User.objects.create_superuser(email="root2@lumeo.test", username="root2", password="Passw0rd!x")
    bl = Company.objects.create(name="BRANDLUMEO MARKETING LLP", slug="brandlumeo-exp", currency="INR", status="active")
    afthab = User.objects.create_user(email="afthab2@bl.test", username="afthab2", first_name="Afthab", password="Passw0rd!x", company=bl, role="staff")

    sa = APIClient()
    sa.force_authenticate(user=root)

    # First batch from Custom Report
    res1 = sa.post(f"/api/v1/saas/tenants/{bl.id}/data-import/", {"mode": "commit", "files": [_build_custom_workbook()]})
    assert res1.status_code == 201
    assert res1.data["imported"]["expenses"] == 4

    # Second batch from standalone Expense Report (uses Invoice No + Order No. in Item Details)
    prev2 = sa.post(f"/api/v1/saas/tenants/{bl.id}/data-import/", {"mode": "preview", "files": [_build_standalone_expense_workbook()]})
    assert prev2.status_code == 200, prev2.data
    assert prev2.data["summary"]["expenses_to_import"] == 2  # 28/07 recycled ref + 26/04 subscription
    assert prev2.data["summary"]["duplicates_skipped"] == 2  # 26/07 + 30/09 already in DB

    res2 = sa.post(f"/api/v1/saas/tenants/{bl.id}/data-import/", {"mode": "commit", "files": [_build_standalone_expense_workbook()]})
    assert res2.status_code == 201, res2.data
    assert res2.data["imported"]["expenses"] == 2

    water = ExpenseClaim.objects.get(company=bl, expense_date=date(2026, 7, 28), user=afthab)
    assert water.title == "BOUGHT WATER"
    assert water.amount == Decimal("140.00")
    assert water.external_ref == "EX-BL-2026-07-57#3"  # #1 & #2 already used by 26/07 and 27/07

    claude = ExpenseClaim.objects.get(company=bl, external_ref="EX-BL-2026-04-15")
    assert claude.title == "PAID FOR AI CLAUDE SUBSCRIPTION"
    assert claude.amount == Decimal("1964.33")

    # Third batch: uploading CustomReport where AI CLAUDE is rounded (1964.00 vs 1964.33)
    # must NOT duplicate EX-BL-2026-04-15, and compact customer name matches existing CRM customer
    Customer.objects.create(company=bl, name="BESTFLOWERS")
    wb_round = openpyxl.Workbook()
    cws = wb_round.active
    cws.title = "Custom Report"
    cws.append(["Date", "Reference No", "Party Name", "Category Name", "Type", "Total", "Payment Type", "Paid", "Received", "Balance", "Due Date", "Status", "Description"])
    cws.append(["26/04/2026", "EX-BL-2026-04-15", "", "MARKETING EXPENCE", "Expense", 1964, "AFTHAB", 1964, "", 0, "", "Paid", ""])
    cws.append(["09/02/2026", "ED/CL/INV/0000199", "Best Flowers", "", "Sale", 5000, "Cash", "", 5000, 0, "", "Paid", ""])
    iws = wb_round.create_sheet("Item Details")
    iws.append(["Date", "Invoice No./Txn No.", "Party Name", "Item Name", "Item Code", "Category", "Description", "Challan/Order No.", "Quantity", "Unit", "UnitPrice", "Tax Percent", "Tax", "Transaction Type", "Amount"])
    iws.append(["26/04/2026", "EX-BL-2026-04-15", "", "PAID FOR AI CLAUDE SUBSCRIPTION", "", "", "", "", 1, "", 1964, 0, 0, "Expense", 1964])
    iws.append(["09/02/2026", "ED/CL/INV/0000199", "Best Flowers", "Logo Package", "", "", "", "", 1, "", 5000, 0, 0, "Sale", 5000])
    rbuf = io.BytesIO()
    wb_round.save(rbuf)
    rfile = SimpleUploadedFile("RoundAndCompact.xlsx", rbuf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    res3 = sa.post(f"/api/v1/saas/tenants/{bl.id}/data-import/", {"mode": "commit", "files": [rfile]})
    assert res3.status_code == 201, res3.data
    assert res3.data["imported"]["expenses"] == 0  # rounded 1964.00 skipped against 1964.33
    assert res3.data["imported"]["invoices"] == 1
    assert res3.data["imported"]["customers"] == 0  # reused existing BESTFLOWERS


