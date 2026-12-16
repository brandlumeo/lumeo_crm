"""Incremental Vyapar Excel importer scoped to a single tenant company.

Supports exports:
- Sale Report + Item Details
- Purchase Report (Purchase & Purchase FA) + Item Details
- Expense Report + Item Details (with Invoice No / Order No.)
- Custom Report (All Transactions: Sale, Estimate, Proforma Invoice, Purchase, Purchase FA,
  Purchase Order, Payment-In, Payment-Out, Expense, EMI Paid) + Item Details
- Party Report (Customers & Vendors contact enrichment)
- Stock Detail Report / Item Catalog exports (Products)

Includes multi-layer duplicate detection against both intra-batch duplicates and
already-existing CRM records inside the target company.
"""
from __future__ import annotations

import re
import uuid
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from django.db import transaction
from django.utils import timezone
import openpyxl

from accounts.models import User
from attendance.models import ExpenseClaim
from crm.models import (
    Bill,
    BillItem,
    BillPayment,
    Customer,
    Invoice,
    InvoiceLineItem,
    InvoicePayment,
    Product,
    PurchaseOrder,
    PurchaseOrderItem,
    Quote,
    QuoteLineItem,
    Vendor,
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
    if any(k in cat for k in ("UTILITIES", "RENT", "ELECTRICITY", "INTERNET", "BROADBAND", "PHONE")):
        return ExpenseClaim.Category.UTILITIES
    if any(k in cat for k in ("FOOD", "BEVARAGE", "BEVERAGE", "FESTIVAL", "WELFARE", "MEAL")):
        return ExpenseClaim.Category.MEALS
    if any(k in cat for k in ("DTDC", "COURIER", "LOGISTIC", "FREIGHT", "TRANSPORT")):
        return ExpenseClaim.Category.LOGISTICS
    if any(k in cat for k in ("GROCER", "WATER", "OFFICE ASSET", "FA", "WASTE", "STATIONERY", "TOOLS", "HARDWARE", "REPAIR", "MAINTENANCE")):
        return ExpenseClaim.Category.OFFICE
    if any(k in cat for k in ("CLIENT SERVICE", "BUSSINESS MEET", "BUSINESS MEET", "OFFICIAL PURPOSE", "PROFESSIONAL", "LABOUR", "LABOR")):
        return ExpenseClaim.Category.PROFESSIONAL
    return ExpenseClaim.Category.MISC


def _is_salary_category(raw: str, title: str) -> bool:
    return "salary" in _norm_ws(raw).lower() or _norm_ws(title).lower().startswith("salary")


def _normalize_person_spelling(text: str) -> str:
    t = _norm_ws(text).lower()
    t = re.sub(r"\b(muhammed|mohammed|mohamed|muhamad)\b", "muhammad", t)
    return t


def _strip_bank_suffix(text: str) -> str:
    t = _normalize_person_spelling(text)
    return re.sub(r"(?:sbi|hdfc|icici|axis|kotak|federal|canara|upi|bank|ac|account)$", "", t).strip()


def _detect_supply_type(company, party_gstin: str) -> str:
    comp_gstin = _norm_ws(getattr(company, "tax_id", "") or "")
    pg = _norm_ws(party_gstin)
    if len(comp_gstin) >= 2 and len(pg) >= 2 and comp_gstin[:2].isdigit() and pg[:2].isdigit():
        return "inter" if comp_gstin[:2] != pg[:2] else "intra"
    return "intra"


def _map_bill_category(items: list[dict], *, is_fixed_asset: bool = False) -> str:
    if is_fixed_asset:
        return Bill.Category.EQUIPMENT
    blob = " ".join(f"{it.get('item_name', '')} {it.get('category', '')}" for it in items).upper()
    if any(k in blob for k in ("CAMERA", "NVR", "DVR", "SWITCH", "POE", "ROUTER", "MONITOR", "PRINTER", "CHAIR", "TABLE", "HDD", "SSD", "UPS", "RACK")):
        return Bill.Category.EQUIPMENT
    if any(k in blob for k in ("CABLE", "WIRE", "CONDUIT", "CONNECTOR", "WALLPLATE", "ADAPTER", "SERVICE")):
        return Bill.Category.RAW_MATERIALS
    return Bill.Category.OTHER


def _map_bill_payment_method(payment_type: str) -> str:
    upper = _norm_ws(payment_type).upper()
    if upper in ("CASH", "RECEPTION"):
        return BillPayment.PaymentMethod.CASH
    if "UPI" in upper or "G PAY" in upper or "GPAY" in upper or "PHONEPE" in upper:
        return BillPayment.PaymentMethod.UPI
    if "CHEQUE" in upper or "CHQ" in upper:
        return BillPayment.PaymentMethod.CHEQUE
    if "CARD" in upper:
        return BillPayment.PaymentMethod.CREDIT_CARD
    return BillPayment.PaymentMethod.BANK_TRANSFER


def _build_user_matcher(company):
    users = list(User.objects.filter(company=company).exclude(role=User.Role.CUSTOMER))
    by_token = {}
    for u in users:
        raw_candidates = [
            _norm_ws(u.first_name),
            _norm_ws(u.last_name),
            _norm_ws(f"{u.first_name} {u.last_name}"),
            _norm_ws(u.username),
            _norm_ws(u.email.split("@")[0] if u.email else ""),
        ]
        for raw_tok in raw_candidates:
            for tok in {raw_tok.lower(), _normalize_person_spelling(raw_tok)}:
                if tok and len(tok) >= 3:
                    by_token.setdefault(tok, u)
                    for word in tok.split():
                        if len(word) >= 4:
                            by_token.setdefault(word, u)
    return {
        "tokens": by_token,
        "company_compact": _compact_party_key(getattr(company, "name", "") or ""),
    }


def _match_user(matcher: dict, payment_type: str):
    key = _norm_ws(payment_type).lower()
    if not key or key in ("cash", "not paid", "reception", "bank", "company"):
        return None
    if matcher.get("company_compact") and _compact_party_key(key) == matcher["company_compact"]:
        return None
    by_token = matcher["tokens"]
    for candidate in (key, _normalize_person_spelling(key), _strip_bank_suffix(key)):
        if not candidate:
            continue
        if candidate in by_token:
            return by_token[candidate]
        parts = candidate.split()
        for word in parts:
            if len(word) >= 4 and word in by_token:
                return by_token[word]
        for tok, u in by_token.items():
            if len(tok) >= 4 and (tok in candidate or (len(candidate) >= 4 and candidate in tok)):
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


def _reconcile_lines_to_total(
    lines: list[dict],
    target_total: Decimal,
    *,
    neg_label: str = "Discount / Rounding Adjustment",
    pos_label: str = "Additional Charges / Adjustment",
    desc: str = "Auto-adjusted to match source total",
    allow_round_off: bool = False,
) -> tuple[list[dict], Decimal]:
    """Ensure line items (plus optional +/-₹1.00 round_off) sum cleanly to `target_total`."""
    items_sum = sum(
        (Decimal(str(it["quantity"])) * Decimal(str(it["unit_price"])) + Decimal(str(it.get("tax_amount") or 0)))
        for it in lines
    ).quantize(TWO_DP, rounding=ROUND_HALF_UP)
    diff = (target_total - items_sum).quantize(TWO_DP, rounding=ROUND_HALF_UP)
    round_off = Decimal("0.00")
    if abs(diff) >= Decimal("0.01"):
        if allow_round_off and abs(diff) <= Decimal("1.00"):
            round_off = diff
        else:
            lines.append({
                "item_name": neg_label if diff < 0 else pos_label,
                "description": desc,
                "hsn_sac_code": "",
                "item_code": "",
                "quantity": 1,
                "unit": "",
                "unit_price": diff,
                "tax_rate": Decimal("0.00"),
                "tax_amount": Decimal("0.00"),
                "amount": diff,
            })
    return lines, round_off


def _compute_subtotal_and_tax(lines: list[dict]) -> tuple[Decimal, Decimal, Decimal]:
    subtotal = sum(
        (Decimal(str(it["quantity"])) * Decimal(str(it["unit_price"])) for it in lines),
        Decimal("0.00"),
    ).quantize(TWO_DP, rounding=ROUND_HALF_UP)
    tax = sum(
        (
            Decimal(str(it["quantity"])) * Decimal(str(it["unit_price"])) * Decimal(str(it.get("tax_rate") or 0)) / Decimal("100")
            for it in lines
        ),
        Decimal("0.00"),
    ).quantize(TWO_DP, rounding=ROUND_HALF_UP)
    return subtotal, tax, (subtotal + tax).quantize(TWO_DP, rounding=ROUND_HALF_UP)


def _match_product_from_maps(name: str, item_code: str, prod_by_sku: dict, prod_by_name: dict, prod_by_compact: dict):
    sku_k = _norm_ws(item_code).lower()
    if sku_k and sku_k in prod_by_sku:
        return prod_by_sku[sku_k]
    nkey = _norm_party_key(name)
    if nkey and nkey in prod_by_name:
        return prod_by_name[nkey]
    ckey = _compact_party_key(name)
    if ckey and ckey in prod_by_compact:
        return prod_by_compact[ckey]
    return None


def parse_vyapar_workbooks(files) -> dict:
    """Parse one or more uploaded Vyapar Excel workbooks into normalized structures."""
    sales_by_ref: dict[str, dict] = {}
    estimates_by_ref: dict[str, dict] = {}
    purchases_by_key: dict[str, dict] = {}
    pos_by_ref: dict[str, dict] = {}
    expenses_list: list[dict] = []
    parties_catalog: list[dict] = []
    products_catalog: list[dict] = []
    stock_rows: list[dict] = []
    item_meta_by_sku: dict[str, dict] = {}
    item_meta_by_name: dict[str, dict] = {}
    items_by_file_ref_date: dict[tuple[str, str, str], list[dict]] = defaultdict(list)
    items_by_file_ref_only: dict[tuple[str, str], list[dict]] = defaultdict(list)
    items_by_ref_date: dict[tuple[str, str], list[dict]] = defaultdict(list)
    items_by_ref_only: dict[str, list[dict]] = defaultdict(list)
    items_by_date_party: dict[tuple[str, str], list[dict]] = defaultdict(list)
    files_with_item_details: set[str] = set()
    ignored_proforma: list[dict] = []
    ignored_payment_in: list[dict] = []
    ignored_payment_out: list[dict] = []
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
                sheet_kind = None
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
                    if any(k in hm for k in ("party name", "name")) and any(
                        k in hm for k in ("phone no.", "phone no", "phone", "email", "gstin", "receivable balance", "payable balance", "address", "billing address")
                    ):
                        header_idx = i
                        hmap = hm
                        sheet_kind = "party_report"
                        break
                    if "item name" in hm and any(
                        k in hm for k in ("closing quantity", "quantity in", "begining quantity", "opening quantity", "sale amount", "purchase amount")
                    ):
                        header_idx = i
                        hmap = hm
                        sheet_kind = "stock_detail"
                        break
                    if "item name" in hm and any(k in hm for k in ("sale price", "saleprice", "hsn", "hsn/sac", "item code")):
                        header_idx = i
                        hmap = hm
                        sheet_kind = "product_catalog"
                        break

                if header_idx is None:
                    continue

                for r in rows[header_idx + 1 :]:
                    if not r or all(v is None or _norm_ws(v) == "" for v in r):
                        continue
                    # Skip export summary footer "Total" row across possible columns
                    first_text = _norm_ws(r[0] if len(r) > 0 else "")
                    if first_text.lower() == "total" or any(
                        _norm_ws(_get_col(r, hmap, col)).lower() == "total"
                        for col in ("Party Phone No.", "Transaction Type", "Type", "Payment Type", "Category Name", "Party Name", "Name", "GSTIN", "Item Name")
                    ):
                        continue

                    if sheet_kind == "item_details":
                        files_with_item_details.add(fname)
                        tx_date = _parse_date(_get_col(r, hmap, "Date"))
                        ref_no = _norm_ws(_get_col(r, hmap, "Invoice No./Txn No.", "Order No.", "Order No", "Reference No"))
                        party_name = _norm_ws(_get_col(r, hmap, "Party Name"))
                        item_name = _norm_ws(_get_col(r, hmap, "Item Name"))
                        if not item_name:
                            continue
                        if not ref_no and not (tx_date and party_name):
                            continue
                        qty_dec = _to_dec(_get_col(r, hmap, "Quantity"))
                        if qty_dec <= 0:
                            qty_dec = Decimal("1")
                        qty_int = max(1, int(qty_dec.to_integral_value(rounding=ROUND_HALF_UP)))
                        unit_price = _to_dec(_get_col(r, hmap, "UnitPrice", "Unit Price"))
                        amt = _to_dec(_get_col(r, hmap, "Amount"))
                        if unit_price == 0 and amt > 0 and qty_int > 0:
                            unit_price = (amt / Decimal(qty_int)).quantize(TWO_DP, rounding=ROUND_HALF_UP)
                        item_code = _norm_ws(_get_col(r, hmap, "Item Code"))
                        hsn_sac = _norm_ws(_get_col(r, hmap, "HSN/SAC", "HSN"))
                        unit_val = _norm_ws(_get_col(r, hmap, "Unit"))
                        tax_rate = _to_dec(_get_col(r, hmap, "Tax Percent"))
                        tax_amt = _to_dec(_get_col(r, hmap, "Tax"))
                        tx_type = _norm_ws(_get_col(r, hmap, "Transaction Type"))
                        cat_val = _norm_ws(_get_col(r, hmap, "Category", "Category Name"))

                        item_rec = {
                            "date_iso": tx_date.isoformat() if tx_date else "",
                            "ref_ci": ref_no.lower(),
                            "party_name": party_name,
                            "item_name": item_name,
                            "item_code": item_code,
                            "hsn_sac_code": hsn_sac,
                            "category": cat_val,
                            "description": _norm_ws(_get_col(r, hmap, "Description")),
                            "quantity": qty_int,
                            "unit": unit_val,
                            "unit_price": unit_price,
                            "tax_rate": tax_rate,
                            "tax_amount": tax_amt,
                            "tx_type": tx_type,
                            "amount": amt,
                            "source_file": fname,
                        }
                        if ref_no:
                            if item_rec["date_iso"]:
                                items_by_file_ref_date[(fname, item_rec["date_iso"], item_rec["ref_ci"])].append(item_rec)
                                items_by_ref_date[(item_rec["date_iso"], item_rec["ref_ci"])].append(item_rec)
                            items_by_file_ref_only[(fname, item_rec["ref_ci"])].append(item_rec)
                            items_by_ref_only[item_rec["ref_ci"]].append(item_rec)
                        elif item_rec["date_iso"] and party_name:
                            items_by_date_party[(item_rec["date_iso"], _norm_party_key(party_name))].append(item_rec)

                        # Enrich product metadata catalog from real transaction items (exclude expense rows)
                        if tx_type.lower() not in ("expense", ""):
                            sku_k = item_code.lower()
                            name_k = _norm_party_key(item_name)
                            for bucket, bk in ((item_meta_by_sku, sku_k), (item_meta_by_name, name_k)):
                                if not bk:
                                    continue
                                meta = bucket.setdefault(bk, {
                                    "sku": "", "hsn_sac_code": "", "unit": "",
                                    "tax_rate": Decimal("0.00"), "sale_price": Decimal("0.00"), "category": "",
                                })
                                if item_code and not meta["sku"]:
                                    meta["sku"] = item_code
                                if hsn_sac and not meta["hsn_sac_code"]:
                                    meta["hsn_sac_code"] = hsn_sac
                                if unit_val and not meta["unit"]:
                                    meta["unit"] = unit_val
                                if tax_rate > 0 and meta["tax_rate"] == 0:
                                    meta["tax_rate"] = tax_rate
                                if cat_val and not meta["category"]:
                                    meta["category"] = cat_val
                                if tx_type.lower() in ("sale", "estimate") and unit_price > 0:
                                    meta["sale_price"] = unit_price

                    elif sheet_kind == "sale_report":
                        raw_sale_rows.append((r, hmap, fname))

                    elif sheet_kind == "expense_report":
                        raw_expense_rows.append((r, hmap, fname))

                    elif sheet_kind == "custom_report":
                        raw_custom_rows.append((r, hmap, fname))

                    elif sheet_kind == "party_report":
                        pname = _norm_ws(_get_col(r, hmap, "Party Name", "Name"))
                        if pname and pname.lower() != "total":
                            parties_catalog.append({
                                "name": pname,
                                "phone": _norm_ws(_get_col(r, hmap, "Phone No.", "Phone No", "Phone", "Mobile")),
                                "email": _norm_ws(_get_col(r, hmap, "Email")),
                                "gstin": _norm_ws(_get_col(r, hmap, "GSTIN")),
                                "address": _norm_ws(_get_col(r, hmap, "Billing Address", "Address")),
                            })

                    elif sheet_kind == "stock_detail":
                        iname = _norm_ws(_get_col(r, hmap, "Item Name"))
                        if iname and iname.lower() != "total":
                            stock_rows.append({
                                "name": iname,
                                "sku": _norm_ws(_get_col(r, hmap, "Item Code")),
                                "unit": _norm_ws(_get_col(r, hmap, "Unit")),
                                "category": _norm_ws(_get_col(r, hmap, "Category")),
                                "qty_in": _to_dec(_get_col(r, hmap, "Quantity In")),
                                "purchase_amount": _to_dec(_get_col(r, hmap, "Purchase Amount")),
                                "qty_out": _to_dec(_get_col(r, hmap, "Quantity Out")),
                                "sale_amount": _to_dec(_get_col(r, hmap, "Sale Amount")),
                            })

                    elif sheet_kind == "product_catalog":
                        iname = _norm_ws(_get_col(r, hmap, "Item Name"))
                        if iname and iname.lower() != "total":
                            products_catalog.append({
                                "name": iname,
                                "sku": _norm_ws(_get_col(r, hmap, "Item Code")),
                                "price": _to_dec(_get_col(r, hmap, "Sale price", "Sale Price")),
                                "description": _norm_ws(_get_col(r, hmap, "Description")),
                                "hsn_sac_code": _norm_ws(_get_col(r, hmap, "HSN/SAC", "HSN")),
                                "unit": _norm_ws(_get_col(r, hmap, "Unit")),
                                "tax_rate": _to_dec(_get_col(r, hmap, "Tax Rate", "Tax %", "Tax Percent")),
                            })
        finally:
            wb.close()

    # Merge Stock Detail rows + Item Details metadata into products_catalog
    merged_products: dict[str, dict] = {}

    def _upsert_product(rec: dict):
        sku_k = _norm_ws(rec.get("sku", "")).lower()
        name_k = _norm_party_key(rec["name"])
        pkey = f"sku:{sku_k}" if sku_k else f"name:{name_k}"
        meta = (item_meta_by_sku.get(sku_k) if sku_k else None) or item_meta_by_name.get(name_k) or {}
        if not rec.get("hsn_sac_code") and meta.get("hsn_sac_code"):
            rec["hsn_sac_code"] = meta["hsn_sac_code"]
        if not rec.get("unit") and meta.get("unit"):
            rec["unit"] = meta["unit"]
        if (rec.get("tax_rate") or Decimal("0.00")) == 0 and meta.get("tax_rate", Decimal("0.00")) > 0:
            rec["tax_rate"] = meta["tax_rate"]
        if (rec.get("price") or Decimal("0.00")) == 0 and meta.get("sale_price", Decimal("0.00")) > 0:
            rec["price"] = meta["sale_price"]
        if not rec.get("sku") and meta.get("sku"):
            rec["sku"] = meta["sku"]
        if not rec.get("description") and meta.get("category"):
            rec["description"] = meta["category"]

        existing = merged_products.get(pkey)
        if not existing:
            # Secondary match by name if same item appeared once without SKU and once with SKU
            for mk, mv in merged_products.items():
                if _norm_party_key(mv["name"]) == name_k:
                    existing = mv
                    break
        if existing:
            for fld in ("sku", "hsn_sac_code", "unit", "description"):
                if not existing.get(fld) and rec.get(fld):
                    existing[fld] = rec[fld]
            if existing.get("tax_rate", Decimal("0.00")) == 0 and rec.get("tax_rate", Decimal("0.00")) > 0:
                existing["tax_rate"] = rec["tax_rate"]
            if existing.get("price", Decimal("0.00")) == 0 and rec.get("price", Decimal("0.00")) > 0:
                existing["price"] = rec["price"]
        else:
            merged_products[pkey] = rec

    for p in products_catalog:
        _upsert_product(p)
    for sr in stock_rows:
        unit_sale = Decimal("0.00")
        if sr["qty_out"] > 0 and sr["sale_amount"] > 0:
            unit_sale = (sr["sale_amount"] / sr["qty_out"]).quantize(TWO_DP, rounding=ROUND_HALF_UP)
        _upsert_product({
            "name": sr["name"],
            "sku": sr["sku"],
            "price": unit_sale,
            "description": sr["category"],
            "hsn_sac_code": "",
            "unit": sr["unit"],
            "tax_rate": Decimal("0.00"),
        })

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

    def _purchase_dedup_key(ref_no: str, dt: date | None, party_name: str, total: Decimal, is_fa: bool) -> str:
        ref_ci = ref_no.lower()
        date_iso = dt.isoformat() if dt else ""
        pcomp = _compact_party_key(party_name)
        if ref_ci:
            return f"ref:{date_iso}:{pcomp}:{ref_ci}" if pcomp else f"ref:{ref_ci}"
        return f"noref:{date_iso}:{pcomp}:{total}:{'fa' if is_fa else 'p'}"

    def _synthetic_bill_ref(dt: date | None, party_name: str, total: Decimal, is_fa: bool) -> str:
        d_str = dt.strftime("%Y%m%d") if dt else "NODATE"
        p_slug = re.sub(r"[^A-Z0-9]+", "", (party_name or "VENDOR").upper())[:8] or "VENDOR"
        prefix = "PFA" if is_fa else "PUR"
        amt_int = int(total.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        return f"{prefix}-{d_str}-{p_slug}-{amt_int}"

    def _upsert_purchase(rec: dict):
        key = rec["merge_key"]
        if key in purchases_by_key:
            existing = purchases_by_key[key]
            for fld in ("phone", "gstin", "description", "payment_type", "vendor_ref"):
                if not existing.get(fld) and rec.get(fld):
                    existing[fld] = rec[fld]
            if not existing.get("due_date") and rec.get("due_date"):
                existing["due_date"] = rec["due_date"]
            if rec.get("is_fixed_asset"):
                existing["is_fixed_asset"] = True
        else:
            purchases_by_key[key] = rec

    for r, hmap, fname in raw_sale_rows:
        tx_type = _norm_ws(_get_col(r, hmap, "Transaction Type")).lower()
        inv_no = _norm_ws(_get_col(r, hmap, "Invoice No"))
        dt = _parse_date(_get_col(r, hmap, "Date"))
        due_dt = _parse_date(_get_col(r, hmap, "Due Date"))
        party_name = _norm_ws(_get_col(r, hmap, "Party Name"))
        gstin = _norm_ws(_get_col(r, hmap, "GSTIN"))
        phone = _norm_ws(_get_col(r, hmap, "Party Phone No."))
        total = _to_dec(_get_col(r, hmap, "Total Amount"))
        paid_or_recv = _to_dec(_get_col(r, hmap, "Received/Paid Amount"))
        balance = _to_dec(_get_col(r, hmap, "Balance Due"))
        pay_type = _norm_ws(_get_col(r, hmap, "Payment Type"))
        status_raw = _norm_ws(_get_col(r, hmap, "Status"))
        desc = _norm_ws(_get_col(r, hmap, "Description"))

        if tx_type in ("purchase", "purchase fa"):
            is_fa = tx_type == "purchase fa"
            if not party_name and total == 0:
                continue
            v_ref = inv_no or _synthetic_bill_ref(dt, party_name, total, is_fa)
            _upsert_purchase({
                "merge_key": _purchase_dedup_key(inv_no, dt, party_name, total, is_fa),
                "raw_ref_ci": inv_no.lower(),
                "vendor_ref": v_ref,
                "vendor_ref_ci": v_ref.lower(),
                "date": dt,
                "due_date": due_dt,
                "party_name": party_name,
                "gstin": gstin,
                "phone": phone,
                "total": total,
                "paid": paid_or_recv,
                "balance": balance,
                "payment_type": pay_type,
                "status_raw": status_raw,
                "description": desc,
                "is_fixed_asset": is_fa,
                "source_file": fname,
            })
            continue

        if tx_type and tx_type != "sale":
            continue
        if not inv_no:
            continue
        _upsert_sale({
            "ref_no": inv_no,
            "ref_ci": inv_no.lower(),
            "date": dt,
            "due_date": due_dt,
            "party_name": party_name,
            "gstin": gstin,
            "phone": phone,
            "total": total,
            "received": paid_or_recv,
            "balance": balance,
            "payment_type": pay_type,
            "status_raw": status_raw,
            "description": desc,
            "source_file": fname,
        })

    for r, hmap, fname in raw_custom_rows:
        tx_type = _norm_ws(_get_col(r, hmap, "Type"))
        tx_lower = tx_type.lower()
        ref_no = _norm_ws(_get_col(r, hmap, "Reference No"))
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

        if tx_lower in ("purchase", "purchase fa"):
            is_fa = tx_lower == "purchase fa"
            if not party_name and total == 0:
                continue
            v_ref = ref_no or _synthetic_bill_ref(dt, party_name, total, is_fa)
            _upsert_purchase({
                "merge_key": _purchase_dedup_key(ref_no, dt, party_name, total, is_fa),
                "raw_ref_ci": ref_no.lower(),
                "vendor_ref": v_ref,
                "vendor_ref_ci": v_ref.lower(),
                "date": dt,
                "due_date": due_dt,
                "party_name": party_name,
                "gstin": "",
                "phone": "",
                "total": total,
                "paid": paid,
                "balance": balance,
                "payment_type": pay_type,
                "status_raw": status_raw,
                "description": desc,
                "is_fixed_asset": is_fa,
                "source_file": fname,
            })
            continue

        if tx_lower == "emi paid":
            if total > 0 or paid > 0:
                d_iso = dt.isoformat() if dt else ""
                emi_ref = ref_no or f"EMI-{d_iso or 'TXN'}-{int(paid or total)}"
                _append_expense_row(
                    source_kind="custom_report_emi",
                    fname=fname,
                    dt=dt,
                    ref_no=emi_ref,
                    cat_name=cat_name or "EMI / Finance Charge",
                    pay_type=pay_type,
                    status_raw=status_raw,
                    desc=desc or party_name,
                    paid=paid or total,
                    total=total,
                )
            continue

        if not ref_no and tx_lower != "expense":
            continue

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
        elif tx_lower == "purchase order":
            key = ref_no.lower()
            if key not in pos_by_ref:
                pos_by_ref[key] = {
                    "ref_no": ref_no,
                    "ref_ci": key,
                    "date": dt,
                    "due_date": due_dt,
                    "party_name": party_name,
                    "total": total,
                    "status_raw": status_raw,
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
        elif tx_lower == "payment-out":
            ignored_payment_out.append({
                "ref_no": ref_no,
                "date": dt.isoformat() if dt else "",
                "party_name": party_name,
                "paid": str(paid or total),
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

    def _pick_source_items(fname: str, d_iso: str, ref_ci: str, party_name: str = "") -> list[dict]:
        if fname in files_with_item_details:
            if ref_ci:
                return items_by_file_ref_date.get((fname, d_iso, ref_ci)) or items_by_file_ref_only.get((fname, ref_ci)) or []
            if d_iso and party_name:
                return [
                    it for it in items_by_date_party.get((d_iso, _norm_party_key(party_name)), [])
                    if it.get("source_file") == fname
                ]
            return []
        if ref_ci:
            return items_by_ref_date.get((d_iso, ref_ci)) or items_by_ref_only.get(ref_ci) or []
        if d_iso and party_name:
            return items_by_date_party.get((d_iso, _norm_party_key(party_name)), [])
        return []

    # Attach line items onto Sales, Estimates, Purchases (Bills), and Purchase Orders
    for inv in sales_by_ref.values():
        d_iso = inv["date"].isoformat() if inv["date"] else ""
        matched = _pick_source_items(inv["source_file"], d_iso, inv["ref_ci"])
        inv["items"] = [it for it in matched if not it["tx_type"] or it["tx_type"].lower() == "sale"]
        if not inv["items"] and matched:
            inv["items"] = matched

    for est in estimates_by_ref.values():
        d_iso = est["date"].isoformat() if est["date"] else ""
        matched = _pick_source_items(est["source_file"], d_iso, est["ref_ci"])
        est["items"] = [it for it in matched if not it["tx_type"] or it["tx_type"].lower() == "estimate"]
        if not est["items"] and matched:
            est["items"] = matched

    for pur in purchases_by_key.values():
        d_iso = pur["date"].isoformat() if pur["date"] else ""
        matched = _pick_source_items(pur["source_file"], d_iso, pur.get("raw_ref_ci", ""), pur["party_name"])
        allowed_types = ("purchase", "purchase fa")
        pur["items"] = [it for it in matched if not it["tx_type"] or it["tx_type"].lower() in allowed_types]
        if not pur["items"] and matched:
            pur["items"] = matched

    for po in pos_by_ref.values():
        d_iso = po["date"].isoformat() if po["date"] else ""
        matched = _pick_source_items(po["source_file"], d_iso, po["ref_ci"])
        po["items"] = [it for it in matched if not it["tx_type"] or "order" in it["tx_type"].lower()]
        if not po["items"] and matched:
            po["items"] = matched

    return {
        "files_read": files_read,
        "sales": list(sales_by_ref.values()),
        "estimates": list(estimates_by_ref.values()),
        "purchases": list(purchases_by_key.values()),
        "purchase_orders": list(pos_by_ref.values()),
        "expenses": expenses_list,
        "parties": parties_catalog,
        "products": list(merged_products.values()),
        "ignored_proforma": ignored_proforma,
        "ignored_payment_in": ignored_payment_in,
        "ignored_payment_out": ignored_payment_out,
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

    # Index Party Report contacts by party key for both Customers and Vendors
    party_contacts: dict[str, dict] = {}
    for p in parsed["parties"]:
        for pk in (_norm_party_key(p["name"]), _compact_party_key(p["name"])):
            if pk and pk not in party_contacts:
                party_contacts[pk] = p

    existing_vendors = list(Vendor.objects.filter(company=company))
    vendor_by_name = {_norm_party_key(v.name): v for v in existing_vendors if v.name}
    vendor_by_compact = {_compact_party_key(v.name): v for v in existing_vendors if _compact_party_key(v.name)}
    vendor_by_phone = {_norm_phone_tail(v.phone or ""): v for v in existing_vendors if _norm_phone_tail(v.phone or "")}

    existing_bills = list(Bill.objects.select_related("vendor").filter(company=company))
    bill_by_vendor_ref: set[tuple[int, str]] = set()
    bill_by_ref_only: dict[str, Bill] = {}
    for b in existing_bills:
        if b.vendor_reference:
            vr_ci = _norm_ws(b.vendor_reference).lower()
            bill_by_vendor_ref.add((b.vendor_id, vr_ci))
            bill_by_ref_only.setdefault(vr_ci, b)

    existing_pos = list(PurchaseOrder.objects.select_related("vendor").filter(company=company))
    po_by_num = {_norm_ws(po.po_number).lower(): po for po in existing_pos}

    existing_products = list(Product.objects.filter(company=company))
    prod_by_sku = {_norm_ws(pr.sku).lower(): pr for pr in existing_products if _norm_ws(pr.sku)}
    prod_by_name = {_norm_party_key(pr.name): pr for pr in existing_products if pr.name}
    prod_by_compact = {_compact_party_key(pr.name): pr for pr in existing_products if _compact_party_key(pr.name)}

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
                "hsn_sac_code": "",
                "item_code": "",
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
        lines, _ = _reconcile_lines_to_total(
            lines,
            inv["total"],
            neg_label="Discount / Rounding Adjustment",
            pos_label="Additional Charges / Adjustment",
            desc="Auto-adjusted to match source invoice total",
        )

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
                "hsn_sac_code": "",
                "item_code": "",
                "quantity": 1,
                "unit": "",
                "unit_price": est["total"],
                "tax_rate": Decimal("0.00"),
                "tax_amount": Decimal("0.00"),
                "amount": est["total"],
            }]

        lines, _ = _reconcile_lines_to_total(
            lines,
            est["total"],
            neg_label="Package Discount / Adjustment",
            pos_label="Adjustment",
            desc="Auto-adjusted to match source quotation total",
        )
        planned_quotes.append({**est, "lines": lines})

    # Plan Products (from Stock Detail + Product Catalog + Item Details)
    planned_products = []
    matched_products_count = 0
    seen_batch_products: set[str] = set()
    for prod in parsed["products"]:
        existing_prod = _match_product_from_maps(
            prod["name"], prod.get("sku", ""), prod_by_sku, prod_by_name, prod_by_compact
        )
        if existing_prod:
            matched_products_count += 1
            continue
        bkey = f"sku:{prod['sku'].lower()}" if prod.get("sku") else f"name:{_norm_party_key(prod['name'])}"
        if bkey in seen_batch_products:
            continue
        seen_batch_products.add(bkey)
        planned_products.append(prod)

    # Plan Vendors (from Purchases & Purchase Orders, enriched with Party Report)
    planned_vendors: dict[str, dict] = {}
    matched_vendors: dict[str, int] = {}

    def _find_existing_vendor(name: str, phone: str):
        nkey = _norm_party_key(name)
        if nkey and nkey in vendor_by_name:
            return vendor_by_name[nkey]
        ckey = _compact_party_key(name)
        if ckey and ckey in vendor_by_compact:
            return vendor_by_compact[ckey]
        pkey = _norm_phone_tail(phone)
        if pkey and pkey in vendor_by_phone:
            return vendor_by_phone[pkey]
        return None

    def _touch_vendor(name: str, phone: str = "", gstin: str = "", email: str = "", address: str = ""):
        nkey = _norm_party_key(name)
        if not nkey:
            return None
        pc_meta = party_contacts.get(nkey) or party_contacts.get(_compact_party_key(name)) or {}
        phone = phone or pc_meta.get("phone", "")
        gstin = gstin or pc_meta.get("gstin", "")
        email = email or pc_meta.get("email", "")
        address = address or pc_meta.get("address", "")

        ex = _find_existing_vendor(name, phone)
        if ex:
            matched_vendors[nkey] = ex.id
            return ex
        if nkey not in planned_vendors:
            planned_vendors[nkey] = {
                "name": _norm_ws(name),
                "phone": phone,
                "email": email,
                "gstin": gstin,
                "address": address,
            }
        else:
            pv = planned_vendors[nkey]
            if not pv["phone"] and phone:
                pv["phone"] = phone
            if not pv["gstin"] and gstin:
                pv["gstin"] = gstin
            if not pv["email"] and email:
                pv["email"] = email
            if not pv["address"] and address:
                pv["address"] = address
        return None

    def _find_fuzzy_bill(vendor_obj, party_name: str, total: Decimal, tx_date: date | None):
        nkey = _norm_party_key(party_name)
        ckey = _compact_party_key(party_name)
        t2 = total.quantize(TWO_DP)
        for b in existing_bills:
            b_tot = Decimal(str(b.net_payable or b.total_amount or 0)).quantize(TWO_DP)
            if b_tot != t2:
                continue
            same_v = (vendor_obj and b.vendor_id == vendor_obj.id) or (
                _norm_party_key(b.vendor.name) == nkey or (ckey and _compact_party_key(b.vendor.name) == ckey)
            )
            if not same_v:
                continue
            if tx_date and b.bill_date and abs((b.bill_date - tx_date).days) <= 7:
                return b
        return None

    # Plan Purchases / Purchase FA -> Bills
    planned_bills = []
    seen_batch_bill_keys: set[tuple] = set()
    for pur in parsed["purchases"]:
        ex_v = _touch_vendor(pur["party_name"], pur["phone"], pur["gstin"]) if pur["party_name"] else None
        vref_ci = pur["vendor_ref_ci"]
        dt_val = pur["date"]
        t2 = pur["total"].quantize(TWO_DP)

        b_batch_key = (dt_val.isoformat() if dt_val else "", _compact_party_key(pur["party_name"]), vref_ci, t2)
        if b_batch_key in seen_batch_bill_keys:
            duplicates.append({
                "kind": "Purchase / Bill",
                "ref": pur["vendor_ref"],
                "party": pur["party_name"],
                "amount": str(t2),
                "reason": "Duplicate purchase row inside uploaded Excel export",
            })
            continue
        seen_batch_bill_keys.add(b_batch_key)

        if ex_v and (ex_v.id, vref_ci) in bill_by_vendor_ref:
            duplicates.append({
                "kind": "Purchase / Bill",
                "ref": pur["vendor_ref"],
                "party": pur["party_name"],
                "amount": str(t2),
                "reason": f"Already exists in CRM Bills ({pur['vendor_ref']})",
            })
            continue
        if not pur["party_name"] and vref_ci in bill_by_ref_only:
            ex_b = bill_by_ref_only[vref_ci]
            duplicates.append({
                "kind": "Purchase / Bill",
                "ref": pur["vendor_ref"],
                "party": pur["party_name"],
                "amount": str(t2),
                "reason": f"Already exists in CRM Bills ({ex_b.bill_number})",
            })
            continue

        fuzzy_b = _find_fuzzy_bill(ex_v, pur["party_name"], t2, dt_val) if skip_suspected_duplicates else None
        if fuzzy_b:
            duplicates.append({
                "kind": "Purchase / Bill",
                "ref": pur["vendor_ref"],
                "party": pur["party_name"],
                "amount": str(t2),
                "reason": f"Matches existing CRM Bill {fuzzy_b.bill_number} (same vendor, total & date window)",
            })
            continue

        lines = list(pur["items"])
        if not lines:
            lines = [{
                "item_name": pur["description"] or ("Fixed Asset Purchase" if pur["is_fixed_asset"] else "Purchased Goods / Services"),
                "description": "",
                "hsn_sac_code": "",
                "item_code": "",
                "quantity": 1,
                "unit": "",
                "unit_price": t2,
                "tax_rate": Decimal("0.00"),
                "tax_amount": Decimal("0.00"),
                "amount": t2,
            }]
        lines, round_off = _reconcile_lines_to_total(
            lines,
            t2,
            neg_label="Purchase Discount / Adjustment",
            pos_label="Additional Purchase Charges / Adjustment",
            desc="Auto-adjusted to match source purchase total",
            allow_round_off=True,
        )
        planned_bills.append({**pur, "lines": lines, "round_off": round_off})

    # Plan Purchase Orders
    planned_pos = []
    for po in parsed["purchase_orders"]:
        _touch_vendor(po["party_name"]) if po["party_name"] else None
        exact_po = po_by_num.get(po["ref_ci"])
        if exact_po:
            duplicates.append({
                "kind": "Purchase Order",
                "ref": po["ref_no"],
                "party": po["party_name"],
                "amount": str(po["total"]),
                "reason": f"Already exists in CRM POs ({exact_po.po_number})",
            })
            continue
        lines = list(po["items"])
        if not lines:
            lines = [{
                "item_name": po["description"] or "Purchase Order Items",
                "description": "",
                "hsn_sac_code": "",
                "item_code": "",
                "quantity": 1,
                "unit": "",
                "unit_price": po["total"],
                "tax_rate": Decimal("0.00"),
                "tax_amount": Decimal("0.00"),
                "amount": po["total"],
            }]
        lines, _ = _reconcile_lines_to_total(
            lines,
            po["total"],
            neg_label="Discount / Adjustment",
            pos_label="Additional Charges / Adjustment",
            desc="Auto-adjusted to match source Purchase Order total",
        )
        planned_pos.append({**po, "lines": lines})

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
    if parsed["ignored_payment_out"]:
        anomalies.append({
            "kind": "Payment-Out Rows Excluded",
            "ref": f"{len(parsed['ignored_payment_out'])} rows",
            "detail": "Standalone Payment-Out rows are not imported separately because each Purchase / Bill's Paid amount already records vendor settlements cleanly without double-counting.",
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
        "planned_vendors": list(planned_vendors.values()),
        "matched_vendors_count": len(matched_vendors),
        "planned_products": planned_products,
        "matched_products_count": matched_products_count,
        "planned_invoices": planned_invoices,
        "planned_quotes": planned_quotes,
        "planned_bills": planned_bills,
        "planned_pos": planned_pos,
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
    tot_bills = sum((b["total"] for b in plan["planned_bills"]), Decimal("0.00"))
    tot_bills_paid = sum((b["paid"] for b in plan["planned_bills"]), Decimal("0.00"))
    tot_bills_pending = sum((max(b["total"] - b["paid"], Decimal("0.00")) for b in plan["planned_bills"]), Decimal("0.00"))
    tot_exp = sum((e["amount"] for e in plan["planned_expenses"]), Decimal("0.00"))

    return {
        "company": {"id": str(company.id), "name": company.name},
        "files_read": parsed["files_read"],
        "summary": {
            "customers_new": len(plan["planned_customers"]),
            "customers_matched": plan["matched_customers_count"],
            "vendors_new": len(plan["planned_vendors"]),
            "vendors_matched": plan["matched_vendors_count"],
            "products_new": len(plan["planned_products"]),
            "products_matched": plan["matched_products_count"],
            "invoices_to_import": len(plan["planned_invoices"]),
            "quotes_to_import": len(plan["planned_quotes"]),
            "bills_to_import": len(plan["planned_bills"]),
            "purchase_orders_to_import": len(plan["planned_pos"]),
            "expenses_to_import": len(plan["planned_expenses"]),
            "duplicates_skipped": len(plan["duplicates"]),
            "salaries_skipped": plan["salaries_skipped"],
            "proforma_skipped": len(parsed["ignored_proforma"]),
            "payment_in_skipped": len(parsed["ignored_payment_in"]),
            "payment_out_skipped": len(parsed["ignored_payment_out"]),
            "total_sales_amount": str(tot_sales.quantize(TWO_DP)),
            "total_received_amount": str(tot_recv.quantize(TWO_DP)),
            "total_pending_amount": str(tot_pending.quantize(TWO_DP)),
            "total_bills_amount": str(tot_bills.quantize(TWO_DP)),
            "total_bills_paid_amount": str(tot_bills_paid.quantize(TWO_DP)),
            "total_bills_pending_amount": str(tot_bills_pending.quantize(TWO_DP)),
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
        "sample_bills": [
            {
                "vendor_reference": b["vendor_ref"],
                "date": b["date"].isoformat() if b["date"] else "",
                "vendor": b["party_name"],
                "total": str(b["total"]),
                "paid": str(b["paid"]),
                "balance": str(max(b["total"] - b["paid"], Decimal("0.00"))),
                "items_count": len(b["lines"]),
                "kind": "Fixed Asset" if b["is_fixed_asset"] else "Purchase",
            }
            for b in plan["planned_bills"][:15]
        ],
        "sample_products": [
            {
                "name": p["name"],
                "sku": p.get("sku", ""),
                "hsn_sac_code": p.get("hsn_sac_code", ""),
                "unit": p.get("unit", ""),
                "price": str(p.get("price") or Decimal("0.00")),
                "tax_rate": str(p.get("tax_rate") or Decimal("0.00")),
            }
            for p in plan["planned_products"][:15]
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


def _calc_tax_split(
    lines: list[dict],
    *,
    tax_regime: str,
    supply_type: str,
    round_off: Decimal = Decimal("0.00"),
) -> dict[str, Decimal]:
    """Compute subtotal, GST split, and total matching SalesTaxMixin & Bill.recalculate_totals."""
    subtotal = Decimal("0.00")
    tax = Decimal("0.00")
    for it in lines:
        line = Decimal(str(it["quantity"])) * Decimal(str(it["unit_price"]))
        subtotal += line
        tax += line * Decimal(str(it.get("tax_rate") or 0)) / Decimal("100")
    subtotal = subtotal.quantize(TWO_DP, rounding=ROUND_HALF_UP)
    tax = tax.quantize(TWO_DP, rounding=ROUND_HALF_UP)
    cgst = sgst = igst = Decimal("0.00")
    if tax_regime == "in_gst":
        if supply_type == "inter":
            igst = tax
        else:
            half = (tax / 2).quantize(TWO_DP, rounding=ROUND_HALF_UP)
            cgst, sgst = half, tax - half
    ro = min(max(round_off, Decimal("-1.00")), Decimal("1.00")).quantize(TWO_DP)
    return {
        "subtotal": subtotal,
        "tax_amount": tax,
        "cgst_amount": cgst,
        "sgst_amount": sgst,
        "igst_amount": igst,
        "round_off": ro,
        "total": (subtotal + tax + ro).quantize(TWO_DP, rounding=ROUND_HALF_UP),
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
    created_vendors = 0
    created_products = 0
    created_invoices = 0
    created_quotes = 0
    created_bills = 0
    created_pos = 0
    created_expenses = 0

    default_tax_regime = Bill.default_tax_regime(company)
    currency = company.currency or "INR"

    with transaction.atomic():
        # Cache existing customers & batch-create new ones
        existing = list(Customer.objects.filter(company=company))
        cust_by_name = {_norm_party_key(c.name): c for c in existing if c.name}
        cust_by_compact = {_compact_party_key(c.name): c for c in existing if _compact_party_key(c.name)}
        cust_by_phone = {_norm_phone_tail(c.phone): c for c in existing if _norm_phone_tail(c.phone)}

        customers_to_update: list[Customer] = []
        customers_to_update_ids: set[int] = set()
        new_customers_to_create: list[Customer] = []

        def _stage_customer(name: str, phone: str = "", gstin: str = "", email: str = "", address: str = "") -> Customer:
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
                if dirty and cust.pk and cust.pk not in customers_to_update_ids:
                    customers_to_update_ids.add(cust.pk)
                    customers_to_update.append(cust)
                return cust

            cust = Customer(
                company=company,
                name=_norm_ws(name)[:255] or "Unnamed Customer",
                email=email,
                phone=(phone or "")[:20],
                tax_id=(gstin or "")[:30],
                custom_data={"address": address} if address else {},
            )
            new_customers_to_create.append(cust)
            created_customers += 1
            if nkey:
                cust_by_name[nkey] = cust
            if ckey:
                cust_by_compact[ckey] = cust
            if pkey:
                cust_by_phone[pkey] = cust
            return cust

        for pc in plan["planned_customers"]:
            _stage_customer(pc["name"], pc["phone"], pc["gstin"], pc["email"], pc["address"])
        for q_data in plan["planned_quotes"]:
            if q_data["party_name"]:
                _stage_customer(q_data["party_name"])
        for inv_data in plan["planned_invoices"]:
            if inv_data["party_name"]:
                _stage_customer(inv_data["party_name"], inv_data["phone"], inv_data["gstin"])
            else:
                _stage_customer("Walk-in Customer")

        if customers_to_update:
            Customer.objects.bulk_update(customers_to_update, ["phone", "tax_id", "email", "custom_data"], batch_size=500)
        if new_customers_to_create:
            Customer.objects.bulk_create(new_customers_to_create, batch_size=500)

        # Cache existing vendors & batch-create new ones
        existing_vendors = list(Vendor.objects.filter(company=company))
        vend_by_name = {_norm_party_key(v.name): v for v in existing_vendors if v.name}
        vend_by_compact = {_compact_party_key(v.name): v for v in existing_vendors if _compact_party_key(v.name)}
        vend_by_phone = {_norm_phone_tail(v.phone or ""): v for v in existing_vendors if _norm_phone_tail(v.phone or "")}

        vendors_to_update: list[Vendor] = []
        vendors_to_update_ids: set[int] = set()
        new_vendors_to_create: list[Vendor] = []

        def _stage_vendor(name: str, phone: str = "", gstin: str = "", email: str = "", address: str = "") -> Vendor:
            nonlocal created_vendors
            nkey = _norm_party_key(name)
            ckey = _compact_party_key(name)
            pkey = _norm_phone_tail(phone)
            vend = (
                vend_by_name.get(nkey)
                or (vend_by_compact.get(ckey) if ckey else None)
                or (vend_by_phone.get(pkey) if pkey else None)
            )
            if vend:
                dirty = False
                if phone and not vend.phone:
                    vend.phone = phone[:50]
                    dirty = True
                if gstin and not vend.tax_id:
                    vend.tax_id = gstin[:100]
                    dirty = True
                if email and not vend.email:
                    vend.email = email
                    dirty = True
                if address and not vend.address:
                    vend.address = address
                    dirty = True
                if dirty and vend.pk and vend.pk not in vendors_to_update_ids:
                    vendors_to_update_ids.add(vend.pk)
                    vendors_to_update.append(vend)
                return vend

            vend = Vendor(
                company=company,
                name=_norm_ws(name)[:255] or "Unnamed Vendor",
                email=email or None,
                phone=(phone or "")[:50] or None,
                tax_id=(gstin or "")[:100] or None,
                address=address or None,
                currency=currency,
            )
            new_vendors_to_create.append(vend)
            created_vendors += 1
            if nkey:
                vend_by_name[nkey] = vend
            if ckey:
                vend_by_compact[ckey] = vend
            if pkey:
                vend_by_phone[pkey] = vend
            return vend

        for pv in plan["planned_vendors"]:
            _stage_vendor(pv["name"], pv["phone"], pv["gstin"], pv["email"], pv["address"])
        for po_data in plan["planned_pos"]:
            _stage_vendor(po_data["party_name"] or "General Supplier")
        for b_data in plan["planned_bills"]:
            if b_data["party_name"]:
                _stage_vendor(b_data["party_name"], b_data["phone"], b_data["gstin"])
            else:
                _stage_vendor("Cash Supplier")

        if vendors_to_update:
            Vendor.objects.bulk_update(vendors_to_update, ["phone", "tax_id", "email", "address"], batch_size=500)
        if new_vendors_to_create:
            Vendor.objects.bulk_create(new_vendors_to_create, batch_size=500)

        # Batch-create Products and cache lookup maps for Quote / Invoice line items
        existing_prods = list(Product.objects.filter(company=company))
        prod_by_sku = {_norm_ws(p.sku).lower(): p for p in existing_prods if _norm_ws(p.sku)}
        prod_by_name = {_norm_party_key(p.name): p for p in existing_prods if p.name}
        prod_by_compact = {_compact_party_key(p.name): p for p in existing_prods if _compact_party_key(p.name)}

        new_products_to_create: list[Product] = []
        for p_data in plan["planned_products"]:
            prod = Product(
                company=company,
                name=p_data["name"][:255],
                sku=(p_data.get("sku") or "")[:100],
                description=p_data.get("description") or "",
                price=p_data.get("price") or Decimal("0.00"),
                tax_rate=p_data.get("tax_rate") or Decimal("0.00"),
                hsn_sac_code=(p_data.get("hsn_sac_code") or "")[:50] or None,
                unit=(p_data.get("unit") or "")[:50] or None,
            )
            new_products_to_create.append(prod)
            created_products += 1
            if _norm_ws(prod.sku):
                prod_by_sku[_norm_ws(prod.sku).lower()] = prod
            prod_by_name[_norm_party_key(prod.name)] = prod
            if _compact_party_key(prod.name):
                prod_by_compact[_compact_party_key(prod.name)] = prod

        if new_products_to_create:
            Product.objects.bulk_create(new_products_to_create, batch_size=500)

        # Batch-create Quotes / Estimates
        used_quote_nums = {
            q.lower() for q in Quote.objects.values_list("quote_number", flat=True) if q
        }
        quote_objs: list[Quote] = []
        quote_pairs: list[tuple[Quote, dict]] = []
        for q_data in plan["planned_quotes"]:
            cust = _stage_customer(q_data["party_name"]) if q_data["party_name"] else None
            base_qnum = q_data["ref_no"][:50] or f"QUO-{uuid.uuid4().hex[:8].upper()}"
            qnum = base_qnum
            if qnum.lower() in used_quote_nums:
                cand = f"{base_qnum[:38]}-{str(company.id)[:6]}".upper()
                seq = 2
                while cand.lower() in used_quote_nums:
                    cand = f"{base_qnum[:34]}-{str(company.id)[:6]}-{seq}".upper()
                    seq += 1
                qnum = cand
            used_quote_nums.add(qnum.lower())

            tax_fields = _calc_tax_split(q_data["lines"], tax_regime=default_tax_regime, supply_type="intra")
            first_item_name = q_data["lines"][0]["item_name"] if q_data["lines"] else "Quotation"
            quote = Quote(
                company=company,
                customer=cust,
                client_name=q_data["party_name"] if not cust else "",
                quote_number=qnum,
                public_token=uuid.uuid4(),
                title=first_item_name[:255],
                status=Quote.Status.SENT,
                valid_until=q_data["date"],
                content=q_data["description"] or "",
                currency=currency,
                tax_regime=default_tax_regime,
                supply_type="intra",
                subtotal=tax_fields["subtotal"],
                cgst_amount=tax_fields["cgst_amount"],
                sgst_amount=tax_fields["sgst_amount"],
                igst_amount=tax_fields["igst_amount"],
                tax_amount=tax_fields["tax_amount"],
                total=tax_fields["total"],
            )
            quote_objs.append(quote)
            quote_pairs.append((quote, q_data))
            created_quotes += 1

        if quote_objs:
            Quote.objects.bulk_create(quote_objs, batch_size=500)
            quote_line_objs: list[QuoteLineItem] = []
            quotes_to_backdate: list[Quote] = []
            for quote, q_data in quote_pairs:
                for ln in q_data["lines"]:
                    matched_prod = _match_product_from_maps(
                        ln["item_name"], ln.get("item_code", ""), prod_by_sku, prod_by_name, prod_by_compact
                    )
                    quote_line_objs.append(QuoteLineItem(
                        quote=quote,
                        product=matched_prod,
                        name=ln["item_name"][:255],
                        description=ln.get("description") or "",
                        hsn_sac_code=(ln.get("hsn_sac_code") or "")[:50] or None,
                        quantity=ln["quantity"],
                        unit=(ln.get("unit") or "")[:50],
                        unit_price=ln["unit_price"],
                        tax_rate=ln.get("tax_rate") or Decimal("0.00"),
                    ))
                if q_data["date"]:
                    quote.created_at = timezone.make_aware(datetime.combine(q_data["date"], datetime.min.time()))
                    quotes_to_backdate.append(quote)
            if quote_line_objs:
                QuoteLineItem.objects.bulk_create(quote_line_objs, batch_size=500)
            if quotes_to_backdate:
                Quote.objects.bulk_update(quotes_to_backdate, ["created_at"], batch_size=500)

        # Batch-create Invoices + Recorded Received Payments
        used_inv_nums = {
            n.lower() for n in Invoice.objects.filter(company=company).values_list("invoice_number", flat=True) if n
        }
        invoice_objs: list[Invoice] = []
        invoice_pairs: list[tuple[Invoice, dict, date, Decimal]] = []
        for inv_data in plan["planned_invoices"]:
            cust = (
                _stage_customer(inv_data["party_name"], inv_data["phone"], inv_data["gstin"])
                if inv_data["party_name"] else _stage_customer("Walk-in Customer")
            )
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

            base_inum = inv_data["ref_no"][:50] or f"INV-{uuid.uuid4().hex[:8].upper()}"
            inum = base_inum
            seq = 2
            while inum.lower() in used_inv_nums:
                inum = f"{base_inum[:45]}-{seq}"
                seq += 1
            used_inv_nums.add(inum.lower())

            cust_gstin = inv_data.get("gstin") or (cust.tax_id or "")
            supply_type = _detect_supply_type(company, cust_gstin)
            tax_fields = _calc_tax_split(inv_data["lines"], tax_regime=default_tax_regime, supply_type=supply_type)
            invoice = Invoice(
                company=company,
                customer=cust,
                customer_tax_id=cust_gstin[:30],
                invoice_number=inum,
                public_token=uuid.uuid4(),
                status=st,
                issue_date=issue_dt,
                due_date=due_dt,
                notes=inv_data["description"] or "",
                currency=currency,
                tax_regime=default_tax_regime,
                supply_type=supply_type,
                subtotal=tax_fields["subtotal"],
                cgst_amount=tax_fields["cgst_amount"],
                sgst_amount=tax_fields["sgst_amount"],
                igst_amount=tax_fields["igst_amount"],
                tax_amount=tax_fields["tax_amount"],
                total=tax_fields["total"],
            )
            invoice_objs.append(invoice)
            invoice_pairs.append((invoice, inv_data, issue_dt, recv))
            created_invoices += 1

        if invoice_objs:
            Invoice.objects.bulk_create(invoice_objs, batch_size=500)
            inv_line_objs: list[InvoiceLineItem] = []
            inv_pay_objs: list[InvoicePayment] = []
            invoices_to_backdate: list[Invoice] = []
            for invoice, inv_data, issue_dt, recv in invoice_pairs:
                for ln in inv_data["lines"]:
                    matched_prod = _match_product_from_maps(
                        ln["item_name"], ln.get("item_code", ""), prod_by_sku, prod_by_name, prod_by_compact
                    )
                    inv_line_objs.append(InvoiceLineItem(
                        invoice=invoice,
                        product=matched_prod,
                        name=ln["item_name"][:255],
                        description=ln.get("description") or "",
                        hsn_sac_code=(ln.get("hsn_sac_code") or "")[:50] or None,
                        quantity=ln["quantity"],
                        unit=(ln.get("unit") or "")[:50],
                        unit_price=ln["unit_price"],
                        tax_rate=ln.get("tax_rate") or Decimal("0.00"),
                    ))
                if recv > 0:
                    pay_method_label = inv_data["payment_type"] or "Bank Transfer"
                    if pay_method_label.upper() == "NOT PAID":
                        pay_method_label = "Bank Transfer"
                    inv_pay_objs.append(InvoicePayment(
                        invoice=invoice,
                        amount=min(recv, invoice.total) if invoice.total > 0 else recv,
                        payment_date=issue_dt,
                        payment_method=pay_method_label[:50],
                        receipt_number=f"IMP-{uuid.uuid4().hex[:10].upper()}",
                        public_token=uuid.uuid4(),
                        notes="Imported from Excel",
                    ))
                invoice.created_at = timezone.make_aware(datetime.combine(issue_dt, datetime.min.time()))
                invoices_to_backdate.append(invoice)
            if inv_line_objs:
                InvoiceLineItem.objects.bulk_create(inv_line_objs, batch_size=500)
            if inv_pay_objs:
                InvoicePayment.objects.bulk_create(inv_pay_objs, batch_size=500)
            if invoices_to_backdate:
                Invoice.objects.bulk_update(invoices_to_backdate, ["created_at"], batch_size=500)

        # Batch-create Purchase Orders
        po_objs: list[PurchaseOrder] = []
        po_pairs: list[tuple[PurchaseOrder, dict, date]] = []
        for po_data in plan["planned_pos"]:
            vend = _stage_vendor(po_data["party_name"] or "General Supplier")
            issue_dt = po_data["date"] or timezone.localdate()
            subtotal, tax_amt, _ = _compute_subtotal_and_tax(po_data["lines"])
            po_total = po_data["total"].quantize(TWO_DP) if po_data["total"] > 0 else (subtotal + tax_amt).quantize(TWO_DP)
            po = PurchaseOrder(
                company=company,
                vendor=vend,
                assigned_to=actor_user,
                po_number=po_data["ref_no"][:50],
                public_token=uuid.uuid4(),
                issue_date=issue_dt,
                expected_delivery_date=po_data.get("due_date"),
                status=PurchaseOrder.Status.SENT,
                currency=currency,
                subtotal=subtotal,
                tax_amount=tax_amt,
                total_amount=po_total,
                notes=po_data.get("description") or "Imported from Excel",
            )
            po_objs.append(po)
            po_pairs.append((po, po_data, issue_dt))
            created_pos += 1

        if po_objs:
            PurchaseOrder.objects.bulk_create(po_objs, batch_size=500)
            po_line_objs: list[PurchaseOrderItem] = []
            pos_to_backdate: list[PurchaseOrder] = []
            for po, po_data, issue_dt in po_pairs:
                for ln in po_data["lines"]:
                    qty_dec = Decimal(str(ln["quantity"]))
                    po_line_objs.append(PurchaseOrderItem(
                        purchase_order=po,
                        description=ln["item_name"][:500],
                        quantity=qty_dec,
                        unit_price=ln["unit_price"],
                        tax_rate=ln.get("tax_rate") or Decimal("0.00"),
                        total=(qty_dec * Decimal(str(ln["unit_price"]))).quantize(TWO_DP, rounding=ROUND_HALF_UP),
                    ))
                po.created_at = timezone.make_aware(datetime.combine(issue_dt, datetime.min.time()))
                pos_to_backdate.append(po)
            if po_line_objs:
                PurchaseOrderItem.objects.bulk_create(po_line_objs, batch_size=500)
            if pos_to_backdate:
                PurchaseOrder.objects.bulk_update(pos_to_backdate, ["created_at"], batch_size=500)

        # Batch-create Bills (Purchases & Purchase FA) + BillPayments
        existing_bill_nums = set(
            Bill.objects.filter(company=company, bill_number__startswith="BILL-").values_list("bill_number", flat=True)
        )
        highest_bill_seq = 0
        for bn in existing_bill_nums:
            m = re.match(r"^BILL-(\d+)$", bn or "")
            if m:
                highest_bill_seq = max(highest_bill_seq, int(m.group(1)))

        bill_objs: list[Bill] = []
        bill_pairs: list[tuple[Bill, dict, date, Decimal]] = []
        for b_data in plan["planned_bills"]:
            vend = (
                _stage_vendor(b_data["party_name"], b_data["phone"], b_data["gstin"])
                if b_data["party_name"] else _stage_vendor("Cash Supplier")
            )
            highest_bill_seq += 1
            bill_num = f"BILL-{highest_bill_seq:05d}"
            while bill_num in existing_bill_nums:
                highest_bill_seq += 1
                bill_num = f"BILL-{highest_bill_seq:05d}"
            existing_bill_nums.add(bill_num)

            bill_dt = b_data["date"] or timezone.localdate()
            due_dt = b_data["due_date"]
            paid_amt = b_data["paid"].quantize(TWO_DP)
            v_gstin = b_data.get("gstin") or (vend.tax_id or "")
            supply_type = _detect_supply_type(company, v_gstin)
            tax_fields = _calc_tax_split(
                b_data["lines"],
                tax_regime=default_tax_regime,
                supply_type=supply_type,
                round_off=b_data.get("round_off") or Decimal("0.00"),
            )
            payable = tax_fields["total"]
            recorded_paid = (min(paid_amt, payable) if payable > 0 else paid_amt) if paid_amt > 0 else Decimal("0.00")
            due_amt = max(payable - recorded_paid, Decimal("0.00"))
            if payable > 0 and due_amt == Decimal("0.00"):
                b_status = Bill.Status.PAID
            elif recorded_paid > Decimal("0.00"):
                b_status = Bill.Status.PARTIAL
            else:
                b_status = Bill.Status.OPEN

            bill = Bill(
                company=company,
                vendor=vend,
                bill_number=bill_num,
                vendor_reference=b_data["vendor_ref"][:100],
                bill_date=bill_dt,
                due_date=due_dt,
                category=_map_bill_category(b_data["lines"], is_fixed_asset=b_data["is_fixed_asset"]),
                status=b_status,
                currency=currency,
                tax_regime=default_tax_regime,
                vendor_tax_id=v_gstin[:30],
                supply_type=supply_type,
                subtotal=tax_fields["subtotal"],
                taxable_amount=tax_fields["subtotal"],
                cgst_amount=tax_fields["cgst_amount"],
                sgst_amount=tax_fields["sgst_amount"],
                igst_amount=tax_fields["igst_amount"],
                tax_amount=tax_fields["tax_amount"],
                round_off=tax_fields["round_off"],
                total_amount=tax_fields["total"],
                net_payable=payable,
                amount_paid=recorded_paid,
                amount_due=due_amt,
                notes=b_data.get("description") or ("Imported Fixed Asset Purchase" if b_data["is_fixed_asset"] else "Imported Purchase"),
            )
            bill_objs.append(bill)
            bill_pairs.append((bill, b_data, bill_dt, recorded_paid))
            created_bills += 1

        if bill_objs:
            Bill.objects.bulk_create(bill_objs, batch_size=500)
            bill_item_objs: list[BillItem] = []
            bill_pay_objs: list[BillPayment] = []
            for bill, b_data, bill_dt, recorded_paid in bill_pairs:
                for ln in b_data["lines"]:
                    qty_dec = Decimal(str(ln["quantity"]))
                    bill_item_objs.append(BillItem(
                        bill=bill,
                        description=ln["item_name"][:500],
                        hsn_sac_code=(ln.get("hsn_sac_code") or "")[:20],
                        quantity=qty_dec,
                        unit_price=ln["unit_price"],
                        tax_rate=ln.get("tax_rate") or Decimal("0.00"),
                        total=(qty_dec * Decimal(str(ln["unit_price"]))).quantize(TWO_DP, rounding=ROUND_HALF_UP),
                    ))
                if recorded_paid > 0:
                    bill_pay_objs.append(BillPayment(
                        bill=bill,
                        amount=recorded_paid,
                        payment_date=bill_dt,
                        payment_method=_map_bill_payment_method(b_data.get("payment_type", "")),
                        transaction_id=b_data["vendor_ref"][:255],
                        notes=f"Imported from Excel ({b_data.get('payment_type') or 'Paid'})",
                        created_by=actor_user,
                    ))
            if bill_item_objs:
                BillItem.objects.bulk_create(bill_item_objs, batch_size=500)
            if bill_pay_objs:
                BillPayment.objects.bulk_create(bill_pay_objs, batch_size=500)

        # Batch-create Expenses
        expense_objs: list[ExpenseClaim] = []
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

            expense_objs.append(ExpenseClaim(
                id=uuid.uuid4(),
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
            ))
            created_expenses += 1

        if expense_objs:
            ExpenseClaim.objects.bulk_create(expense_objs, batch_size=500)

    return {
        "company": {"id": str(company.id), "name": company.name},
        "imported": {
            "customers": created_customers,
            "vendors": created_vendors,
            "products": created_products,
            "invoices": created_invoices,
            "quotes": created_quotes,
            "bills": created_bills,
            "purchase_orders": created_pos,
            "expenses": created_expenses,
            "duplicates_skipped": len(plan["duplicates"]),
        },
        "anomalies": plan["anomalies"],
    }

