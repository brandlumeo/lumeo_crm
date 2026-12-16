"""Shared company-scoped document numbering helpers.

Supports optional {YYYY} and {YY} year tokens in InvoiceSettings prefixes,
continues cleanly from existing matching numbers without modifying legacy rows,
and guarantees the generated number does not already exist (case-insensitive).
"""
from __future__ import annotations

import re
from datetime import date

from django.utils import timezone


def resolve_prefix_tokens(prefix: str, target_date: date | None = None) -> str:
    d = target_date or timezone.localdate()
    text = (prefix or "").strip()
    text = text.replace("{YYYY}", f"{d.year:04d}")
    text = text.replace("{YY}", f"{d.year % 100:02d}")
    return text


def get_doc_number_config(company, doc_kind: str, target_date: date | None = None) -> tuple[str, int]:
    """Return (full_prefix, digits) for 'invoice' or 'quote'."""
    settings_obj = None
    if company is not None:
        try:
            settings_obj = company.invoice_settings
        except Exception:
            settings_obj = None

    if doc_kind == "invoice":
        raw_prefix = (getattr(settings_obj, "invoice_prefix", None) or "INV")
        sep_val = getattr(settings_obj, "invoice_separator", None)
        digits = int(getattr(settings_obj, "invoice_digits", None) or 5)
    elif doc_kind == "quote":
        raw_prefix = (getattr(settings_obj, "estimate_prefix", None) or "QT")
        sep_val = getattr(settings_obj, "estimate_separator", None)
        digits = int(getattr(settings_obj, "estimate_digits", None) or 5)
    else:
        raise ValueError(f"Unsupported doc_kind: {doc_kind}")

    separator = "-" if sep_val is None else sep_val
    resolved_prefix = resolve_prefix_tokens(raw_prefix, target_date=target_date)
    if separator and resolved_prefix.endswith(separator):
        resolved_prefix = resolved_prefix[: -len(separator)]
    return f"{resolved_prefix}{separator}", max(1, digits)


def _exists_ci(model_cls, field_name: str, company, candidate: str, company_scoped: bool) -> bool:
    qs = model_cls.objects.filter(**{f"{field_name}__iexact": candidate})
    if company_scoped and company is not None:
        qs = qs.filter(company=company)
    return qs.exists()


def next_available_document_number(company, doc_kind: str, target_date: date | None = None) -> str:
    """Return the next unused formatted number for the company, starting at 0001 for a new prefix/year."""
    from crm.models import Invoice, Quote

    full_prefix, digits = get_doc_number_config(company, doc_kind, target_date=target_date)
    if doc_kind == "invoice":
        model_cls = Invoice
        field_name = "invoice_number"
        company_scoped = True
    elif doc_kind == "quote":
        model_cls = Quote
        field_name = "quote_number"
        # Quote.quote_number is unique=True globally in DB, so uniqueness check spans all rows.
        company_scoped = False
    else:
        raise ValueError(f"Unsupported doc_kind: {doc_kind}")

    pattern = re.compile(rf"^{re.escape(full_prefix)}(\d+)$", re.IGNORECASE)
    qs = model_cls.objects.all()
    if company is not None:
        qs = qs.filter(company=company)

    max_seq = 0
    for val in qs.values_list(field_name, flat=True):
        if not val:
            continue
        m = pattern.match(str(val).strip())
        if m:
            try:
                num = int(m.group(1))
                if num > max_seq:
                    max_seq = num
            except ValueError:
                continue

    seq = max_seq + 1
    while True:
        candidate = f"{full_prefix}{str(seq).zfill(digits)}"
        if not _exists_ci(model_cls, field_name, company, candidate, company_scoped):
            return candidate
        seq += 1

