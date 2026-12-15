"""Incremental Vyapar Excel importer scoped to a single tenant company.

Supports exports:
- Sale Report + Item Details
- Expense Report + Item Details (with Invoice No / Order No.)
- Custom Report (All Transactions: Sale, Estimate, Proforma Invoice, Payment-In, Expense) + Item Details
- Party Report (Customers) / Item Catalog exports

Includes multi-layer duplicate detection against both intra-batch duplicates and
already-existing CRM records inside the target company.
"""
from __future__ import annotations

import re
import uuid
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from django.db import transaction
from django.utils import timezone
import openpyxl

from accounts.models import User
from attendance.models import ExpenseClaim
from crm.models import (
    Customer,
    Invoice,
    InvoiceLineItem,
    InvoicePayment,
    Product,
    Quote,
    QuoteLineItem,
)

TWO_DP = Decimal("0.01")


def _norm_ws(val) -> str:
    if val is None:
        return ""
    return re.sub(r"\s+", " ", str(val)).strip()


def _norm_party_key(name: str) -> str:
    cleaned = _norm_ws(name).rstrip(".").strip().lower()
    # Collapse common trailing noise like "SHEEJA. (SHEEJA)" -> keep base check in helpers too
    return cleaned


def _compact_party_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (name or "").lower())


def _norm_phone_tail(phone: str) -> str:
    digits = re.sub(r"\D+", "", phone or "")
    if len(digits) >= 10:
        return digits[-10:]
    return digits


def _to_dec(val) -> Decimal:
    if val is None or val == "":
        return Decimal("0.00")
    try:
        s = str(val).replace(",", "").replace("₹", "").strip()
        if not s:
            return Decimal("0.00")
        return Decimal(s).quantize(TWO_DP, rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        return Decimal("0.00")


def _parse_date(val) -> date | None:
    if val is None or val == "":
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    s = _norm_ws(val)
    if not s:
        return None
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d/%m/%y", "%d-%m-%y", "%m/%d/%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _map_expense_category(raw: str) -> str:
    cat = _norm_ws(raw).upper()
    if any(k in cat for k in ("MARKETING", "AD PAYMENT", "SASVISION", "HRIDAYAM")):
        return ExpenseClaim.Category.MARKETING
    if any(k in cat for k in ("APPS", "WEBSITE", "RECHARGE", "SOFTWARE")):
        return ExpenseClaim.Category.SOFTWARE
    if any(k in cat for k in ("FUEL", "CONVEYANCE", "TRIP", "TRAVEL")):
        return ExpenseClaim.Category.TRAVEL
    if any(k in cat for k in ("UTILITIES", "RENT", "ELECTRICITY")):
        return ExpenseClaim.Category.UTILITIES
    if any(k in cat for k in ("FOOD", "BEVARAGE", "BEVERAGE", "FESTIVAL", "WELFARE", "MEAL")):
        return ExpenseClaim.Category.MEALS
    if any(k in cat for k in ("DTDC", "COURIER", "LOGISTIC")):
        return ExpenseClaim.Category.LOGISTICS
    if any(k in cat for k in ("GROCER", "WATER", "OFFICE ASSET", "FA", "WASTE", "STATIONERY")):
        return ExpenseClaim.Category.OFFICE
    if any(k in cat for k in ("CLIENT SERVICE", "BUSSINESS MEET", "BUSINESS MEET", "OFFICIAL PURPOSE", "PROFESSIONAL")):
        return ExpenseClaim.Category.PROFESSIONAL
    return ExpenseClaim.Category.MISC


def _is_salary_category(raw: str, title: str) -> bool:
    return "salary" in _norm_ws(raw).lower() or _norm_ws(title).lower().startswith("salary")


def _build_user_matcher(company):
    users = list(User.objects.filter(company=company).exclude(role=User.Role.CUSTOMER))
    by_token = {}
    for u in users:
        candidates = [
            _norm_ws(u.first_name).lower(),
            _norm_ws(u.last_name).lower(),
            _norm_ws(f"{u.first_name} {u.last_name}").lower(),
            _norm_ws(u.username).lower(),
            _norm_ws(u.email.split("@")[0] if u.email else "").lower(),
        ]
        for tok in candidates:
            if tok and len(tok) >= 3:
                by_token.setdefault(tok, u)
                # Also map first word of multi-word names like "Shahabas kc" -> "shahabas"
                first = tok.split()[0]
                if len(first) >= 4:
                    by_token.setdefault(first, u)
    return by_token


def _match_user(by_token: dict, payment_type: str):
    key = _norm_ws(payment_type).lower()
    if not key or key in ("cash", "not paid", "reception"):
        return None
    if key in by_token:
        return by_token[key]
    first = key.split()[0]
    if len(first) >= 4 and first in by_token:
        return by_token[first]
    for tok, u in by_token.items():
        if len(tok) >= 4 and (tok in key or key in tok):
            return u
    return None


def _classify_payment_type(payment_type: str, matched_user):
    raw = _norm_ws(payment_type)
    upper = raw.upper()
    if matched_user is not None:
        return ExpenseClaim.ExpenseType.REIMBURSEMENT, ExpenseClaim.PaymentMethod.PERSONAL_CARD, ExpenseClaim.Status.SETTLED
    if upper in ("CASH", "RECEPTION"):
        return ExpenseClaim.ExpenseType.COMPANY_PAID, ExpenseClaim.PaymentMethod.CASH, ExpenseClaim.Status.SETTLED
    if upper == "NOT PAID":
        return ExpenseClaim.ExpenseType.COMPANY_PAID, ExpenseClaim.PaymentMethod.COMPANY_NETBANKING, ExpenseClaim.Status.APPROVED
    return ExpenseClaim.ExpenseType.COMPANY_PAID, ExpenseClaim.PaymentMethod.COMPANY_NETBANKING, ExpenseClaim.Status.SETTLED


def _header_map(row_values) -> dict[str, int]:
    mapping = {}
    for idx, val in enumerate(row_values):
        label = _norm_ws(val)
        if label:
            mapping[label.lower()] = idx
    return mapping


def _get_col(row_vals, hmap, *names):
    for name in names:
        idx = hmap.get(name.lower())
        if idx is not None and idx < len(row_vals):
            return row_vals[idx]
    return None


def parse_vyapar_workbooks(files) -> dict:
    """Parse one or more uploaded Vyapar Excel workbooks into normalized structures."""
    sales_by_ref: dict[str, dict] = {}
    estimates_by_ref: dict[str, dict] = {}
    expenses_list: list[dict] = []
    parties_catalog: list[dict] = []
    products_catalog: list[dict] = []
    items_by_file_ref_date: dict[tuple[str, str, str], list[dict]] = defaultdict(list)
    items_by_file_ref_only: dict[tuple[str, str], list[dict]] = defaultdict(list)
    items_by_ref_date: dict[tuple[str, str], list[dict]] = defaultdict(list)
    items_by_ref_only: dict[str, list[dict]] = defaultdict(list)
    files_with_item_details: set[str] = set()
    ignored_proforma: list[dict] = []
    ignored_payment_in: list[dict] = []
    files_read: list[str] = []

    raw_custom_rows = []
    raw_sale_rows = []
    raw_expense_rows = []

    for f in files:
        fname = getattr(f, "name", "upload.xlsx")
        files_read.append(fname)
        if hasattr(f, "seek"):
            f.seek(0)
        wb = openpyxl.load_workbook(f, data_only=True, read_only=True)
        try:
            for sheet_name in wb.sheetnames:
                ws = wb[sheet_name]
                rows = list(ws.iter_rows(values_only=True))
                if not rows:
                    continue

                header_idx = None
                hmap = {}
                for i, r in enumerate(rows[:20]):
                    hm = _header_map(r)
                    # Detect sheet kind
                    if ("invoice no./txn no." in hm or "order no." in hm or "order no" in hm) and "item name" in hm:
                        header_idx = i
                        hmap = hm
                        sheet_kind = "item_details"
                        break
                    if "reference no" in hm and "type" in hm and "party name" in hm:
                        header_idx = i
                        hmap = hm
                        sheet_kind = "custom_report"
                        break
                    if "invoice no" in hm and "transaction type" in hm and "party name" in hm:
                        header_idx = i
                        hmap = hm
                        sheet_kind = "sale_report"
                        break
                    if ("invoice no" in hm or "invoice no." in hm) and "category name" in hm and any(
                        k in hm for k in ("total amount", "received/paid amount", "payment type")
                    ):
                        header_idx = i
                        hmap = hm
                        sheet_kind = "expense_report"
                        break
                    if "party name" in hm and any(k in hm for k in ("phone no.", "phone no", "phone", "email", "gstin", "receivable balance", "address", "billing address")):
                        header_idx = i
                        hmap = hm
                        sheet_kind = "party_report"
                        break
                    if "item name" in hm and any(k in hm for k in ("sale price", "saleprice", "hsn", "hsn/sac")):
                        header_idx = i
                        hmap = hm
                        sheet_kind = "product_catalog"
                        break

                if header_idx is None:
                    continue

                for r in rows[header_idx + 1 :]:
                    if not r or all(v is None or _norm_ws(v) == "" for v in r):
                        continue
                    # Skip export summary footer "Total" row (can appear in first col, Party Phone No., Payment Type, etc.)
                    first_text = _norm_ws(r[0] if len(r) > 0 else "")
                    if first_text.lower() == "total" or any(
                        _norm_ws(_get_col(r, hmap, col)).lower() == "total"
                        for col in ("Party Phone No.", "Transaction Type", "Type", "Payment Type", "Category Name", "Party Name")
                    ):
                        continue

                    if sheet_kind == "item_details":
                        files_with_item_details.add(fname)
                        tx_date = _parse_date(_get_col(r, hmap, "Date"))
                        ref_no = _norm_ws(_get_col(r, hmap, "Invoice No./Txn No.", "Order No.", "Order No", "Reference No"))
                        item_name = _norm_ws(_get_col(r, hmap, "Item Name"))
                        if not ref_no or not item_name:
                            continue
                        qty_dec = _to_dec(_get_col(r, hmap, "Quantity"))
                        if qty_dec <= 0:
                            qty_dec = Decimal("1")
                        qty_int = max(1, int(qty_dec.to_integral_value(rounding=ROUND_HALF_UP)))
                        unit_price = _to_dec(_get_col(r, hmap, "UnitPrice", "Unit Price"))
                        amt = _to_dec(_get_col(r, hmap, "Amount"))
                        if unit_price == 0 and amt > 0 and qty_int > 0:
                            unit_price = (amt / Decimal(qty_int)).quantize(TWO_DP, rounding=ROUND_HALF_UP)
                        item_rec = {
                            "date_iso": tx_date.isoformat() if tx_date else "",
                            "ref_ci": ref_no.lower(),
                            "party_name": _norm_ws(_get_col(r, hmap, "Party Name")),
                            "item_name": item_name,
                            "description": _norm_ws(_get_col(r, hmap, "Description")),
                            "quantity": qty_int,
                            "unit": _norm_ws(_get_col(r, hmap, "Unit")),
                            "unit_price": unit_price,
                            "tax_rate": _to_dec(_get_col(r, hmap, "Tax Percent")),
                            "tax_amount": _to_dec(_get_col(r, hmap, "Tax")),
                            "tx_type": _norm_ws(_get_col(r, hmap, "Transaction Type")),
                            "amount": amt,
                        }
                        if item_rec["date_iso"]:
                            items_by_file_ref_date[(fname, item_rec["date_iso"], item_rec["ref_ci"])].append(item_rec)
                            items_by_ref_date[(item_rec["date_iso"], item_rec["ref_ci"])].append(item_rec)
                        items_by_file_ref_only[(fname, item_rec["ref_ci"])].append(item_rec)
                        items_by_ref_only[item_rec["ref_ci"]].append(item_rec)

                    elif sheet_kind == "sale_report":
                        raw_sale_rows.append((r, hmap, fname))

                    elif sheet_kind == "expense_report":
                        raw_expense_rows.append((r, hmap, fname))

                    elif sheet_kind == "custom_report":
                        raw_custom_rows.append((r, hmap, fname))

                    elif sheet_kind == "party_report":
                        pname = _norm_ws(_get_col(r, hmap, "Party Name"))
                        if pname:
                            parties_catalog.append({
                                "name": pname,
                                "phone": _norm_ws(_get_col(r, hmap, "Phone No.", "Phone No", "Phone", "Mobile")),
                                "email": _norm_ws(_get_col(r, hmap, "Email")),
                                "gstin": _norm_ws(_get_col(r, hmap, "GSTIN")),
                                "address": _norm_ws(_get_col(r, hmap, "Billing Address", "Address")),
                            })

                    elif sheet_kind == "product_catalog":
                        iname = _norm_ws(_get_col(r, hmap, "Item Name"))
                        if iname:
                            products_catalog.append({
                                "name": iname,
                                "price": _to_dec(_get_col(r, hmap, "Sale price", "Sale Price")),
                                "description": _norm_ws(_get_col(r, hmap, "Description")),
                                "hsn_sac_code": _norm_ws(_get_col(r, hmap, "HSN/SAC", "HSN")),
                                "tax_rate": _to_dec(_get_col(r, hmap, "Tax Rate", "Tax %")),
                            })
        finally:
            wb.close()

    # Track occurrence index per (source_kind, file, date, ref_no) for split lines sharing one ref no
    expense_item_cursor: dict[tuple[str, str, str, str], int] = defaultdict(int)

    def _append_expense_row(*, source_kind: str, fname: str, dt: date | None, ref_no: str, cat_name: str, pay_type: str, status_raw: str, desc: str, paid: Decimal, total: Decimal):
        date_iso = dt.isoformat() if dt else ""
        ref_ci = ref_no.lower()
        cur_key = (source_kind, fname, date_iso, ref_ci)
        cur_idx = expense_item_cursor[cur_key]
        if fname in files_with_item_details:
            cand_items = items_by_file_ref_date.get((fname, date_iso, ref_ci)) or items_by_file_ref_only.get((fname, ref_ci)) or []
        else:
            cand_items = items_by_ref_date.get((date_iso, ref_ci)) or items_by_ref_only.get(ref_ci) or []
        matched_item = cand_items[cur_idx] if cur_idx < len(cand_items) else (cand_items[0] if len(cand_items) == 1 else None)
        expense_item_cursor[cur_key] += 1

        item_title = matched_item["item_name"] if matched_item else ""
        item_desc = matched_item["description"] if matched_item else ""
        final_title = item_title or cat_name or ref_no or "Business Expense"
        expenses_list.append({
            "ref_no": ref_no,
            "ref_ci": ref_ci,
            "date": dt,
            "category_raw": cat_name,
            "title": final_title[:255],
            "item_description": item_desc,
            "description": desc,
            "amount": paid if paid > 0 else total,
            "payment_type": pay_type,
            "status_raw": status_raw,
            "source_file": fname,
        })

    def _upsert_sale(rec: dict):
        key = rec["ref_ci"]
        if key in sales_by_ref:
            existing = sales_by_ref[key]
            # Enrich missing contact / GST / due_date across Sale Report & Custom Report
            for fld in ("phone", "gstin", "description", "payment_type"):
                if not existing.get(fld) and rec.get(fld):
                    existing[fld] = rec[fld]
            if not existing.get("due_date") and rec.get("due_date"):
                existing["due_date"] = rec["due_date"]
        else:
            sales_by_ref[key] = rec

    for r, hmap, fname in raw_sale_rows:
        tx_type = _norm_ws(_get_col(r, hmap, "Transaction Type")).lower()
        if tx_type and tx_type != "sale":
            continue
        inv_no = _norm_ws(_get_col(r, hmap, "Invoice No"))
        if not inv_no:
            continue
        dt = _parse_date(_get_col(r, hmap, "Date"))
        due_dt = _parse_date(_get_col(r, hmap, "Due Date"))
        _upsert_sale({
            "ref_no": inv_no,
            "ref_ci": inv_no.lower(),
            "date": dt,
            "due_date": due_dt,
            "party_name": _norm_ws(_get_col(r, hmap, "Party Name")),
            "gstin": _norm_ws(_get_col(r, hmap, "GSTIN")),
            "phone": _norm_ws(_get_col(r, hmap, "Party Phone No.")),
            "total": _to_dec(_get_col(r, hmap, "Total Amount")),
            "received": _to_dec(_get_col(r, hmap, "Received/Paid Amount")),
            "balance": _to_dec(_get_col(r, hmap, "Balance Due")),
            "payment_type": _norm_ws(_get_col(r, hmap, "Payment Type")),
            "status_raw": _norm_ws(_get_col(r, hmap, "Status")),
            "description": _norm_ws(_get_col(r, hmap, "Description")),
            "source_file": fname,
        })

    for r, hmap, fname in raw_custom_rows:
        tx_type = _norm_ws(_get_col(r, hmap, "Type"))
        tx_lower = tx_type.lower()
        ref_no = _norm_ws(_get_col(r, hmap, "Reference No"))
        if not ref_no and tx_lower != "expense":
            continue
        dt = _parse_date(_get_col(r, hmap, "Date"))
        due_dt = _parse_date(_get_col(r, hmap, "Due Date"))
        party_name = _norm_ws(_get_col(r, hmap, "Party Name"))
        total = _to_dec(_get_col(r, hmap, "Total"))
        paid = _to_dec(_get_col(r, hmap, "Paid"))
        received = _to_dec(_get_col(r, hmap, "Received"))
        balance = _to_dec(_get_col(r, hmap, "Balance"))
        pay_type = _norm_ws(_get_col(r, hmap, "Payment Type"))
        status_raw = _norm_ws(_get_col(r, hmap, "Status"))
        desc = _norm_ws(_get_col(r, hmap, "Description"))
        cat_name = _norm_ws(_get_col(r, hmap, "Category Name"))

        if tx_lower == "sale":
            _upsert_sale({
                "ref_no": ref_no,
                "ref_ci": ref_no.lower(),
                "date": dt,
                "due_date": due_dt,
                "party_name": party_name,
                "gstin": "",
                "phone": "",
                "total": total,
                "received": received,
                "balance": balance,
                "payment_type": pay_type,
                "status_raw": status_raw,
                "description": desc,
                "source_file": fname,
            })
        elif tx_lower == "estimate":
            key = ref_no.lower()
            if key not in estimates_by_ref:
                estimates_by_ref[key] = {
                    "ref_no": ref_no,
                    "ref_ci": key,
                    "date": dt,
                    "party_name": party_name,
                    "total": total,
                    "description": desc,
                    "source_file": fname,
                }
        elif tx_lower == "proforma invoice":
            ignored_proforma.append({
                "ref_no": ref_no,
                "date": dt.isoformat() if dt else "",
                "party_name": party_name,
                "total": str(total),
            })
        elif tx_lower == "payment-in":
            ignored_payment_in.append({
                "ref_no": ref_no,
                "date": dt.isoformat() if dt else "",
                "party_name": party_name,
                "received": str(received or total),
                "payment_type": pay_type,
                "status": status_raw,
            })
        elif tx_lower == "expense":
            _append_expense_row(
                source_kind="custom_report",
                fname=fname,
                dt=dt,
                ref_no=ref_no,
                cat_name=cat_name,
                pay_type=pay_type,
                status_raw=status_raw,
                desc=desc,
                paid=paid,
                total=total,
            )

    for r, hmap, fname in raw_expense_rows:
        ref_no = _norm_ws(_get_col(r, hmap, "Invoice No", "Invoice No.", "Reference No"))
        dt = _parse_date(_get_col(r, hmap, "Date"))
        cat_name = _norm_ws(_get_col(r, hmap, "Category Name"))
        pay_type = _norm_ws(_get_col(r, hmap, "Payment Type"))
        total = _to_dec(_get_col(r, hmap, "Total Amount", "Total"))
        paid = _to_dec(_get_col(r, hmap, "Received/Paid Amount", "Paid Amount", "Paid"))
        status_raw = _norm_ws(_get_col(r, hmap, "Status"))
        desc = _norm_ws(_get_col(r, hmap, "Description"))
        if not dt and not ref_no and not cat_name:
            continue
        if not ref_no and not cat_name and total == 0 and paid == 0:
            continue
        _append_expense_row(
            source_kind="expense_report",
            fname=fname,
            dt=dt,
            ref_no=ref_no,
            cat_name=cat_name,
            pay_type=pay_type,
            status_raw=status_raw,
            desc=desc,
            paid=paid,
            total=total,
        )

    # Attach line items onto Sales & Estimates
    for inv in sales_by_ref.values():
        d_iso = inv["date"].isoformat() if inv["date"] else ""
        matched = items_by_ref_date.get((d_iso, inv["ref_ci"])) or items_by_ref_only.get(inv["ref_ci"]) or []
        inv["items"] = [it for it in matched if not it["tx_type"] or it["tx_type"].lower() == "sale"]
        if not inv["items"] and matched:
            inv["items"] = matched

    for est in estimates_by_ref.values():
        d_iso = est["date"].isoformat() if est["date"] else ""
        matched = items_by_ref_date.get((d_iso, est["ref_ci"])) or items_by_ref_only.get(est["ref_ci"]) or []
        est["items"] = [it for it in matched if not it["tx_type"] or it["tx_type"].lower() == "estimate"]
        if not est["items"] and matched:
            est["items"] = matched

    return {
        "files_read": files_read,
        "sales": list(sales_by_ref.values()),
        "estimates": list(estimates_by_ref.values()),
        "expenses": expenses_list,
        "parties": parties_catalog,
        "products": products_catalog,
        "ignored_proforma": ignored_proforma,
        "ignored_payment_in": ignored_payment_in,
    }


def _plan_vyapar_import(company, parsed: dict, *, include_salaries: bool = True, skip_suspected_duplicates: bool = True):
    """Compare parsed Vyapar workbooks against existing CRM DB records for `company`."""
    user_map = _build_user_matcher(company)

    existing_customers = list(Customer.objects.filter(company=company))
    cust_by_name = {_norm_party_key(c.name): c for c in existing_customers if c.name}
    cust_by_compact = {_compact_party_key(c.name): c for c in existing_customers if _compact_party_key(c.name)}
    cust_by_phone = {_norm_phone_tail(c.phone): c for c in existing_customers if _norm_phone_tail(c.phone)}

    existing_invoices = list(Invoice.objects.select_related("customer").filter(company=company))
    inv_by_num = {_norm_ws(i.invoice_number).lower(): i for i in existing_invoices}

    existing_quotes = list(Quote.objects.select_related("customer").filter(company=company))
    quote_by_num = {_norm_ws(q.quote_number).lower(): q for q in existing_quotes}

    existing_expenses = list(ExpenseClaim.objects.filter(company=company))
    exp_exact_keys = set()
    exp_refs = set()
    exp_ref_sigs: dict[str, set[tuple]] = defaultdict(set)
    for ex in existing_expenses:
        amt_2 = ex.amount.quantize(TWO_DP)
        t_norm = _norm_ws(ex.title).lower()
        if ex.external_ref:
            ref_k = ex.external_ref.strip().lower()
            exp_refs.add(ref_k)
            exp_ref_sigs[ref_k].add((ex.expense_date, amt_2, t_norm))
        exp_exact_keys.add((ex.expense_date, amt_2, t_norm))

    def _find_existing_customer(name: str, phone: str):
        nkey = _norm_party_key(name)
        if nkey and nkey in cust_by_name:
            return cust_by_name[nkey]
        ckey = _compact_party_key(name)
        if ckey and ckey in cust_by_compact:
            return cust_by_compact[ckey]
        pkey = _norm_phone_tail(phone)
        if pkey and pkey in cust_by_phone:
            return cust_by_phone[pkey]
        return None

    def _find_fuzzy_invoice(party_name: str, phone: str, total: Decimal, tx_date: date | None):
        nkey = _norm_party_key(party_name)
        ckey = _compact_party_key(party_name)
        pkey = _norm_phone_tail(phone)
        t2 = total.quantize(TWO_DP)
        for inv in existing_invoices:
            if inv.total.quantize(TWO_DP) != t2:
                continue
            cname = _norm_party_key(inv.customer.name) if inv.customer else ""
            ccomp = _compact_party_key(inv.customer.name) if inv.customer else ""
            cphone = _norm_phone_tail(inv.customer.phone) if inv.customer else ""
            same_party = (nkey and cname == nkey) or (ckey and ccomp == ckey) or (pkey and cphone == pkey)
            if not same_party:
                continue
            if tx_date and inv.issue_date and abs((inv.issue_date - tx_date).days) <= 14:
                return inv
        return None

    def _find_fuzzy_quote(party_name: str, total: Decimal):
        nkey = _norm_party_key(party_name)
        ckey = _compact_party_key(party_name)
        t2 = total.quantize(TWO_DP)
        for q in existing_quotes:
            if q.total.quantize(TWO_DP) != t2:
                continue
            raw_cname = q.customer.name if q.customer else q.client_name
            cname = _norm_party_key(raw_cname)
            ccomp = _compact_party_key(raw_cname)
            if (nkey and cname == nkey) or (ckey and ccomp == ckey):
                return q
        return None

    # Plan Customers
    planned_customers = {}
    matched_customers = {}

    def _touch_customer(name: str, phone: str = "", gstin: str = "", email: str = "", address: str = ""):
        nkey = _norm_party_key(name)
        if not nkey:
            return
        ex = _find_existing_customer(name, phone)
        if ex:
            matched_customers[nkey] = ex.id
            return
        if nkey not in planned_customers:
            planned_customers[nkey] = {
                "name": _norm_ws(name),
                "phone": phone,
                "email": email,
                "gstin": gstin,
                "address": address,
            }
        else:
            pc = planned_customers[nkey]
            if not pc["phone"] and phone:
                pc["phone"] = phone
            if not pc["gstin"] and gstin:
                pc["gstin"] = gstin
            if not pc["email"] and email:
                pc["email"] = email
            if not pc["address"] and address:
                pc["address"] = address

    for p in parsed["parties"]:
        _touch_customer(p["name"], p["phone"], p["gstin"], p["email"], p["address"])

    duplicates = []
    anomalies = []

    # Plan Invoices
    planned_invoices = []
    for inv in parsed["sales"]:
        if inv["party_name"]:
            _touch_customer(inv["party_name"], inv["phone"], inv["gstin"])
        exact = inv_by_num.get(inv["ref_ci"])
        if exact:
            duplicates.append({
                "kind": "Invoice",
                "ref": inv["ref_no"],
                "party": inv["party_name"],
                "amount": str(inv["total"]),
                "reason": f"Already exists in CRM ({exact.invoice_number})",
            })
            continue
        fuzzy = _find_fuzzy_invoice(inv["party_name"], inv["phone"], inv["total"], inv["date"]) if skip_suspected_duplicates else None
        if fuzzy:
            duplicates.append({
                "kind": "Invoice",
                "ref": inv["ref_no"],
                "party": inv["party_name"],
                "amount": str(inv["total"]),
                "reason": f"Matches existing CRM Invoice {fuzzy.invoice_number} (same customer, total & date window)",
            })
            continue

        lines = list(inv["items"])
        if not lines:
            lines = [{
                "item_name": inv["description"] or "Imported Sale",
                "description": "",
                "quantity": 1,
                "unit": "",
                "unit_price": inv["total"],
                "tax_rate": Decimal("0.00"),
                "tax_amount": Decimal("0.00"),
                "amount": inv["total"],
            }]

        items_sum = sum((Decimal(str(it["quantity"])) * Decimal(str(it["unit_price"])) + Decimal(str(it.get("tax_amount") or 0))) for it in lines).quantize(TWO_DP)
        diff = (inv["total"] - items_sum).quantize(TWO_DP)
        if abs(diff) >= Decimal("0.01"):
            anomalies.append({
                "kind": "Invoice Total Adjustment",
                "ref": inv["ref_no"],
                "detail": f"Item lines sum to ₹{items_sum}, source sale total is ₹{inv['total']}. Added adjustment line of ₹{diff} to preserve exact balance.",
            })
            lines.append({
                "item_name": "Discount / Rounding Adjustment" if diff < 0 else "Additional Charges / Adjustment",
                "description": "Auto-adjusted to match source invoice total",
                "quantity": 1,
                "unit": "",
                "unit_price": diff,
                "tax_rate": Decimal("0.00"),
                "tax_amount": Decimal("0.00"),
                "amount": diff,
            })

        planned_invoices.append({**inv, "lines": lines})

    # Plan Estimates -> Quotes
    planned_quotes = []
    for est in parsed["estimates"]:
        if est["party_name"]:
            _touch_customer(est["party_name"])
        exact = quote_by_num.get(est["ref_ci"])
        if exact:
            duplicates.append({
                "kind": "Estimate / Quote",
                "ref": est["ref_no"],
                "party": est["party_name"],
                "amount": str(est["total"]),
                "reason": f"Already exists in CRM ({exact.quote_number})",
            })
            continue
        fuzzy = _find_fuzzy_quote(est["party_name"], est["total"]) if skip_suspected_duplicates else None
        if fuzzy:
            duplicates.append({
                "kind": "Estimate / Quote",
                "ref": est["ref_no"],
                "party": est["party_name"],
                "amount": str(est["total"]),
                "reason": f"Matches existing CRM Quote {fuzzy.quote_number} (same customer & total)",
            })
            continue

        lines = list(est["items"])
        if not lines:
            lines = [{
                "item_name": est["description"] or "Quotation Package",
                "description": "",
                "quantity": 1,
                "unit": "",
                "unit_price": est["total"],
                "tax_rate": Decimal("0.00"),
                "tax_amount": Decimal("0.00"),
                "amount": est["total"],
            }]

        items_sum = sum((Decimal(str(it["quantity"])) * Decimal(str(it["unit_price"])) + Decimal(str(it.get("tax_amount") or 0))) for it in lines).quantize(TWO_DP)
        diff = (est["total"] - items_sum).quantize(TWO_DP)
        if abs(diff) >= Decimal("0.01"):
            lines.append({
                "item_name": "Package Discount / Adjustment" if diff < 0 else "Adjustment",
                "description": "Auto-adjusted to match source quotation total",
                "quantity": 1,
                "unit": "",
                "unit_price": diff,
                "tax_rate": Decimal("0.00"),
                "tax_amount": Decimal("0.00"),
                "amount": diff,
            })
        planned_quotes.append({**est, "lines": lines})

    # Plan Expenses (with intra-batch dedup + DB dedup)
    planned_expenses = []
    seen_batch_expenses = set()
    ref_occurrence_counter: dict[str, int] = defaultdict(int)
    spender_breakdown: dict[str, dict] = {}
    salaries_skipped = 0

    for exp in parsed["expenses"]:
        if not include_salaries and _is_salary_category(exp["category_raw"], exp["title"]):
            salaries_skipped += 1
            continue
        dt = exp["date"] or timezone.localdate()
        title_norm = _norm_ws(exp["title"]).lower()
        amt_2dp = exp["amount"].quantize(TWO_DP)
        batch_key = (dt, exp["ref_ci"], title_norm, amt_2dp)
        if batch_key in seen_batch_expenses:
            duplicates.append({
                "kind": "Expense",
                "ref": exp["ref_no"],
                "party": exp["payment_type"] or exp["category_raw"],
                "amount": str(amt_2dp),
                "reason": "Duplicate row inside uploaded Excel export",
            })
            continue
        seen_batch_expenses.add(batch_key)

        if (dt, amt_2dp, title_norm) in exp_exact_keys:
            duplicates.append({
                "kind": "Expense",
                "ref": exp["ref_no"],
                "party": exp["payment_type"] or exp["category_raw"],
                "amount": str(amt_2dp),
                "reason": "Already exists in CRM expenses",
            })
            continue

        occ = ref_occurrence_counter[exp["ref_ci"]] + 1
        dup_found = False
        while True:
            candidate_ref = exp["ref_no"] if occ == 1 else f"{exp['ref_no']}#{occ}"
            cand_ci = candidate_ref.lower()
            if cand_ci not in exp_refs:
                break
            sigs = exp_ref_sigs.get(cand_ci, set())
            if any(
                (dt == db_dt and amt_2dp == db_amt)
                or (dt == db_dt and title_norm == db_title and abs(amt_2dp - db_amt) < Decimal("1.00"))
                for (db_dt, db_amt, db_title) in sigs
            ):
                dup_found = True
                break
            occ += 1

        ref_occurrence_counter[exp["ref_ci"]] = occ
        unique_ext_ref = exp["ref_no"] if occ == 1 else f"{exp['ref_no']}#{occ}"
        ext_ref_ci = unique_ext_ref.lower()

        if dup_found:
            duplicates.append({
                "kind": "Expense",
                "ref": unique_ext_ref,
                "party": exp["payment_type"] or exp["category_raw"],
                "amount": str(amt_2dp),
                "reason": "Already exists in CRM expenses",
            })
            continue
        exp_refs.add(ext_ref_ci)
        exp_ref_sigs[ext_ref_ci].add((dt, amt_2dp, title_norm))

        matched_user = _match_user(user_map, exp["payment_type"])
        exp_type, pay_method, st = _classify_payment_type(exp["payment_type"], matched_user)
        mapped_cat = _map_expense_category(exp["category_raw"])

        pt_label = exp["payment_type"] or "Unspecified"
        if pt_label not in spender_breakdown:
            spender_breakdown[pt_label] = {
                "vyapar_payment_type": pt_label,
                "matched_crm_user": (
                    f"{matched_user.first_name} {matched_user.last_name}".strip() or matched_user.email
                    if matched_user else None
                ),
                "expense_type": exp_type,
                "payment_method": pay_method,
                "count": 0,
                "total": Decimal("0.00"),
            }
        spender_breakdown[pt_label]["count"] += 1
        spender_breakdown[pt_label]["total"] += amt_2dp

        planned_expenses.append({
            **exp,
            "external_ref": unique_ext_ref,
            "matched_user": matched_user,
            "expense_type": exp_type,
            "payment_method": pay_method,
            "mapped_category": mapped_cat,
            "status": st,
            "date": dt,
        })

    if parsed["ignored_payment_in"]:
        anomalies.append({
            "kind": "Payment-In Rows Excluded",
            "ref": f"{len(parsed['ignored_payment_in'])} rows",
            "detail": "Standalone Payment-In rows are not imported separately because each Sale invoice's Received Amount already records collected payments cleanly without double-counting.",
        })
    if parsed["ignored_proforma"]:
        anomalies.append({
            "kind": "Proforma Invoices Excluded",
            "ref": f"{len(parsed['ignored_proforma'])} rows",
            "detail": "Proforma Invoices were skipped so they do not duplicate issued Tax/Sale Invoices.",
        })

    return {
        "planned_customers": list(planned_customers.values()),
        "matched_customers_count": len(matched_customers),
        "planned_invoices": planned_invoices,
        "planned_quotes": planned_quotes,
        "planned_expenses": planned_expenses,
        "salaries_skipped": salaries_skipped,
        "duplicates": duplicates,
        "anomalies": anomalies,
        "spender_mapping": [
            {**v, "total": str(v["total"].quantize(TWO_DP))} for v in spender_breakdown.values()
        ],
    }


def preview_vyapar_import(company, files, *, include_salaries: bool = True, skip_suspected_duplicates: bool = True) -> dict:
    parsed = parse_vyapar_workbooks(files)
    plan = _plan_vyapar_import(
        company,
        parsed,
        include_salaries=include_salaries,
        skip_suspected_duplicates=skip_suspected_duplicates,
    )

    tot_sales = sum((i["total"] for i in plan["planned_invoices"]), Decimal("0.00"))
    tot_recv = sum((i["received"] for i in plan["planned_invoices"]), Decimal("0.00"))
    tot_pending = sum((max(i["total"] - i["received"], Decimal("0.00")) for i in plan["planned_invoices"]), Decimal("0.00"))
    tot_exp = sum((e["amount"] for e in plan["planned_expenses"]), Decimal("0.00"))

    return {
        "company": {"id": str(company.id), "name": company.name},
        "files_read": parsed["files_read"],
        "summary": {
            "customers_new": len(plan["planned_customers"]),
            "customers_matched": plan["matched_customers_count"],
            "invoices_to_import": len(plan["planned_invoices"]),
            "quotes_to_import": len(plan["planned_quotes"]),
            "expenses_to_import": len(plan["planned_expenses"]),
            "duplicates_skipped": len(plan["duplicates"]),
            "salaries_skipped": plan["salaries_skipped"],
            "proforma_skipped": len(parsed["ignored_proforma"]),
            "payment_in_skipped": len(parsed["ignored_payment_in"]),
            "total_sales_amount": str(tot_sales.quantize(TWO_DP)),
            "total_received_amount": str(tot_recv.quantize(TWO_DP)),
            "total_pending_amount": str(tot_pending.quantize(TWO_DP)),
            "total_expense_amount": str(tot_exp.quantize(TWO_DP)),
        },
        "spender_mapping": plan["spender_mapping"],
        "duplicates": plan["duplicates"][:100],
        "anomalies": plan["anomalies"],
        "sample_invoices": [
            {
                "invoice_number": i["ref_no"],
                "date": i["date"].isoformat() if i["date"] else "",
                "party": i["party_name"],
                "total": str(i["total"]),
                "received": str(i["received"]),
                "balance": str(max(i["total"] - i["received"], Decimal("0.00"))),
                "items_count": len(i["lines"]),
            }
            for i in plan["planned_invoices"][:15]
        ],
        "sample_quotes": [
            {
                "quote_number": q["ref_no"],
                "date": q["date"].isoformat() if q["date"] else "",
                "party": q["party_name"],
                "total": str(q["total"]),
                "items_count": len(q["lines"]),
            }
            for q in plan["planned_quotes"][:10]
        ],
        "sample_expenses": [
            {
                "ref": e["external_ref"],
                "date": e["date"].isoformat(),
                "title": e["title"],
                "category": e["mapped_category"],
                "spender": (
                    f"{e['matched_user'].first_name} {e['matched_user'].last_name}".strip() or e["matched_user"].email
                    if e["matched_user"] else e["payment_type"] or "Company"
                ),
                "amount": str(e["amount"]),
            }
            for e in plan["planned_expenses"][:15]
        ],
    }


def execute_vyapar_import(company, files, *, actor_user, include_salaries: bool = True, skip_suspected_duplicates: bool = True) -> dict:
    parsed = parse_vyapar_workbooks(files)
    plan = _plan_vyapar_import(
        company,
        parsed,
        include_salaries=include_salaries,
        skip_suspected_duplicates=skip_suspected_duplicates,
    )

    created_customers = 0
    created_invoices = 0
    created_quotes = 0
    created_expenses = 0

    with transaction.atomic():
        # Cache existing customers cleanly
        existing = list(Customer.objects.filter(company=company))
        cust_by_name = {_norm_party_key(c.name): c for c in existing if c.name}
        cust_by_compact = {_compact_party_key(c.name): c for c in existing if _compact_party_key(c.name)}
        cust_by_phone = {_norm_phone_tail(c.phone): c for c in existing if _norm_phone_tail(c.phone)}

        def _get_or_create_customer(name: str, phone: str = "", gstin: str = "", email: str = "", address: str = "") -> Customer:
            nonlocal created_customers
            nkey = _norm_party_key(name)
            ckey = _compact_party_key(name)
            pkey = _norm_phone_tail(phone)
            cust = (
                cust_by_name.get(nkey)
                or (cust_by_compact.get(ckey) if ckey else None)
                or (cust_by_phone.get(pkey) if pkey else None)
            )
            if cust:
                dirty = False
                if phone and not cust.phone:
                    cust.phone = phone[:20]
                    dirty = True
                if gstin and not cust.tax_id:
                    cust.tax_id = gstin[:30]
                    dirty = True
                if email and not cust.email:
                    cust.email = email
                    dirty = True
                if address:
                    cd = cust.custom_data if isinstance(cust.custom_data, dict) else {}
                    if not cd.get("address"):
                        cd["address"] = address
                        cust.custom_data = cd
                        dirty = True
                if dirty:
                    cust.save()
                return cust

            cust = Customer.objects.create(
                company=company,
                name=_norm_ws(name)[:255] or "Unnamed Customer",
                email=email,
                phone=(phone or "")[:20],
                tax_id=(gstin or "")[:30],
                custom_data={"address": address} if address else {},
            )
            created_customers += 1
            if nkey:
                cust_by_name[nkey] = cust
            if ckey:
                cust_by_compact[ckey] = cust
            if pkey:
                cust_by_phone[pkey] = cust
            return cust

        for pc in plan["planned_customers"]:
            _get_or_create_customer(pc["name"], pc["phone"], pc["gstin"], pc["email"], pc["address"])

        # Create Quotes / Estimates
        for q_data in plan["planned_quotes"]:
            cust = _get_or_create_customer(q_data["party_name"]) if q_data["party_name"] else None
            # Guard global uniqueness of quote_number
            qnum = q_data["ref_no"][:50]
            if Quote.objects.filter(quote_number__iexact=qnum).exists():
                qnum = f"{qnum[:38]}-{str(company.id)[:6]}".upper()

            first_item_name = q_data["lines"][0]["item_name"] if q_data["lines"] else "Quotation"
            quote = Quote.objects.create(
                company=company,
                customer=cust,
                client_name=q_data["party_name"] if not cust else "",
                quote_number=qnum,
                title=first_item_name[:255],
                status=Quote.Status.SENT,
                valid_until=q_data["date"],
                content=q_data["description"] or "",
                currency=company.currency or "INR",
            )
            for ln in q_data["lines"]:
                QuoteLineItem.objects.create(
                    quote=quote,
                    name=ln["item_name"][:255],
                    description=ln.get("description") or "",
                    quantity=ln["quantity"],
                    unit=ln.get("unit") or "",
                    unit_price=ln["unit_price"],
                    tax_rate=ln.get("tax_rate") or Decimal("0.00"),
                )
            quote.calculate_totals()
            if q_data["date"]:
                Quote.objects.filter(pk=quote.pk).update(
                    created_at=timezone.make_aware(datetime.combine(q_data["date"], datetime.min.time()))
                )
            created_quotes += 1

        # Create Invoices + Recorded Received Payments
        for inv_data in plan["planned_invoices"]:
            cust = _get_or_create_customer(inv_data["party_name"], inv_data["phone"], inv_data["gstin"]) if inv_data["party_name"] else _get_or_create_customer("Walk-in Customer")
            issue_dt = inv_data["date"] or timezone.localdate()
            due_dt = inv_data["due_date"]
            recv = inv_data["received"].quantize(TWO_DP)
            tot = inv_data["total"].quantize(TWO_DP)

            if tot > 0 and recv >= tot:
                st = Invoice.Status.PAID
            elif recv > 0:
                st = Invoice.Status.PARTIALLY_PAID
            elif due_dt and due_dt < timezone.localdate():
                st = Invoice.Status.OVERDUE
            else:
                st = Invoice.Status.SENT

            invoice = Invoice.objects.create(
                company=company,
                customer=cust,
                customer_tax_id=(inv_data.get("gstin") or "")[:30],
                invoice_number=inv_data["ref_no"][:50],
                status=st,
                issue_date=issue_dt,
                due_date=due_dt,
                notes=inv_data["description"] or "",
                currency=company.currency or "INR",
            )
            for ln in inv_data["lines"]:
                InvoiceLineItem.objects.create(
                    invoice=invoice,
                    name=ln["item_name"][:255],
                    description=ln.get("description") or "",
                    quantity=ln["quantity"],
                    unit=ln.get("unit") or "",
                    unit_price=ln["unit_price"],
                    tax_rate=ln.get("tax_rate") or Decimal("0.00"),
                )
            invoice.calculate_totals()

            if recv > 0:
                pay_method_label = inv_data["payment_type"] or "Bank Transfer"
                if pay_method_label.upper() == "NOT PAID":
                    pay_method_label = "Bank Transfer"
                InvoicePayment.objects.create(
                    invoice=invoice,
                    amount=min(recv, invoice.total) if invoice.total > 0 else recv,
                    payment_date=issue_dt,
                    payment_method=pay_method_label[:50],
                    receipt_number=f"IMP-{uuid.uuid4().hex[:10].upper()}",
                    notes="Imported from Excel",
                )

            Invoice.objects.filter(pk=invoice.pk).update(
                created_at=timezone.make_aware(datetime.combine(issue_dt, datetime.min.time()))
            )
            created_invoices += 1

        # Create Expenses
        for ex_data in plan["planned_expenses"]:
            spender_user = ex_data["matched_user"] or actor_user
            merchant_label = (
                ex_data["category_raw"]
                or (f"Paid by {ex_data['payment_type']}" if ex_data["payment_type"] else "")
            )[:255]
            notes_parts = [f"Import Ref: {ex_data['external_ref']}"]
            if ex_data["payment_type"]:
                notes_parts.append(f"Account/Spender: {ex_data['payment_type']}")
            if ex_data["item_description"]:
                notes_parts.append(ex_data["item_description"])
            if ex_data["description"]:
                notes_parts.append(ex_data["description"])

            ExpenseClaim.objects.create(
                user=spender_user,
                company=company,
                title=ex_data["title"][:255],
                expense_type=ex_data["expense_type"],
                category=ex_data["mapped_category"],
                merchant=merchant_label,
                amount=ex_data["amount"],
                expense_date=ex_data["date"],
                payment_method=ex_data["payment_method"],
                description=" | ".join(notes_parts),
                status=ex_data["status"],
                external_ref=ex_data["external_ref"][:120],
                settled_at=ex_data["date"] if ex_data["status"] == ExpenseClaim.Status.SETTLED else None,
            )
            created_expenses += 1

    return {
        "company": {"id": str(company.id), "name": company.name},
        "imported": {
            "customers": created_customers,
            "invoices": created_invoices,
            "quotes": created_quotes,
            "expenses": created_expenses,
            "duplicates_skipped": len(plan["duplicates"]),
        },
        "anomalies": plan["anomalies"],
    }

