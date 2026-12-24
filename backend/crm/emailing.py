import html
import re
import uuid

from django.conf import settings
from django.core.mail import EmailMessage as DjangoEmailMessage
from django.core.mail import get_connection
from django.utils import timezone

from .models import Activity, EmailAccount, EmailMessage, SMTPConfig

_BLOCK_HTML_RE = re.compile(r"<(?:p|div|table|tr|td|h[1-6]|ul|ol|li|br)\b", re.IGNORECASE)


def build_template_context(*, company, actor_user=None, lead=None, customer=None, deal=None):
    context = {
        "company_name": company.name,
        "record_name": "",
        "name": "",
    }

    if actor_user is not None:
        context["user_name"] = actor_user.get_full_name() or actor_user.username

    if lead is not None:
        context.update(
            {
                "record_name": lead.name,
                "name": lead.name,
                "lead_name": lead.name,
                "lead_email": lead.email,
            }
        )
    elif customer is not None:
        context.update(
            {
                "record_name": customer.name,
                "name": customer.name,
                "customer_name": customer.name,
                "customer_email": customer.email,
            }
        )
    elif deal is not None:
        context.update(
            {
                "record_name": deal.title,
                "name": deal.title,
                "deal_title": deal.title,
                "deal_amount": str(deal.amount),
            }
        )

    return context


def render_template_content(template, context):
    rendered = template or ""
    for key, value in context.items():
        replacement = "" if value is None else str(value)
        rendered = rendered.replace(f"{{{{{key}}}}}", replacement)
        rendered = rendered.replace(f"{{{key}}}", replacement)
    return rendered


def get_company_email_connection(company):
    try:
        smtp_config = SMTPConfig.objects.get(company=company)
        connection = get_connection(
            host=smtp_config.host,
            port=smtp_config.port,
            username=smtp_config.username,
            password=smtp_config.password,
            use_tls=smtp_config.use_tls,
            use_ssl=not smtp_config.use_tls,
            fail_silently=False,
        )
        from_email = smtp_config.from_email
    except SMTPConfig.DoesNotExist:
        connection = get_connection(fail_silently=False)
        from_email = getattr(settings, "DEFAULT_FROM_EMAIL", "noreply@lumeocrm.com")
    return connection, from_email


def _resolve_letterpad_logo_url(company, base_url=None):
    raw_logo = (getattr(company, "email_letterhead_logo", "") or "").strip()
    if not raw_logo:
        try:
            raw_logo = (company.invoice_settings.invoice_logo or "").strip()
        except Exception:
            raw_logo = ""
    if not raw_logo or raw_logo.startswith("data:"):
        return ""
    if raw_logo.startswith(("http://", "https://")):
        return raw_logo
    prefix = (base_url or getattr(settings, "BACKEND_URL", "") or "").rstrip("/")
    if prefix:
        return f"{prefix}{raw_logo if raw_logo.startswith('/') else '/' + raw_logo}"
    return raw_logo


def _format_company_address(company):
    parts = [
        getattr(company, "address_line1", None),
        getattr(company, "address_line2", None),
        getattr(company, "city", None),
        getattr(company, "state", None),
        getattr(company, "postal_code", None),
        getattr(company, "country", None),
    ]
    return ", ".join(p.strip() for p in parts if isinstance(p, str) and p.strip())


def _safe_hex_color(value, default="#1A1714"):
    val = (value or "").strip()
    return val if re.fullmatch(r"#[0-9a-fA-F]{3,8}", val) else default


def _format_email_body_fragment(body_html):
    text = (body_html or "").strip()
    if not text:
        return ""
    if _BLOCK_HTML_RE.search(text):
        return text
    return html.escape(text).replace("\r\n", "\n").replace("\n", "<br />")


def wrap_with_letterpad(*, company, body_html, context=None, base_url=None):
    """Wrap outgoing email HTML in the company's configured letterpad (header, signature, footer)."""
    raw = body_html or ""
    if 'data-lumeo-letterpad="1"' in raw or "<html" in raw.lower():
        return raw

    accent = _safe_hex_color(getattr(company, "email_letterhead_accent_color", None))
    mode = getattr(company, "email_letterhead_mode", "structured") or "structured"
    logo_url = _resolve_letterpad_logo_url(company, base_url=base_url)
    tagline = (getattr(company, "email_letterhead_tagline", "") or "").strip()
    company_email = (getattr(company, "company_email", "") or "").strip()
    company_website = (getattr(company, "company_website", "") or "").strip()
    company_name = html.escape(company.name or "Company")

    if mode == "banner" and logo_url:
        header_html = (
            f'<tr><td style="padding:0;background:#FFFFFF;border-bottom:3px solid {accent};">'
            f'<img src="{html.escape(logo_url)}" alt="{company_name}" '
            f'style="display:block;width:100%;max-width:640px;height:auto;border:0;" />'
            f'</td></tr>'
        )
    else:
        logo_cell = (
            f'<td style="padding-right:16px;vertical-align:middle;width:1%;" nowrap="nowrap">'
            f'<img src="{html.escape(logo_url)}" alt="{company_name}" '
            f'style="display:block;max-height:48px;max-width:160px;width:auto;height:auto;border:0;" />'
            f'</td>'
            if logo_url
            else ""
        )
        tagline_html = (
            f'<div style="font-family:system-ui,-apple-system,sans-serif;font-size:12px;color:#6E685F;margin-top:3px;">'
            f'{html.escape(tagline)}</div>'
            if tagline
            else ""
        )
        contact_lines = []
        if company_email:
            contact_lines.append(html.escape(company_email))
        if company_website:
            contact_lines.append(html.escape(company_website))
        contact_cell = (
            f'<td align="right" style="vertical-align:middle;font-family:system-ui,-apple-system,sans-serif;font-size:11.5px;color:#6E685F;line-height:1.5;">'
            f'{"<br />".join(contact_lines)}</td>'
            if contact_lines
            else ""
        )
        header_html = (
            f'<tr><td style="border-top:4px solid {accent};background:#FFFDF9;padding:22px 30px;border-bottom:1px solid #EAE4D8;">'
            f'<table width="100%" cellpadding="0" cellspacing="0"><tr>'
            f'{logo_cell}'
            f'<td style="vertical-align:middle;">'
            f'<div style="font-family:Georgia,serif;font-size:20px;font-weight:700;color:#1A1714;line-height:1.2;">{company_name}</div>'
            f'{tagline_html}'
            f'</td>'
            f'{contact_cell}'
            f'</tr></table></td></tr>'
        )

    sig_raw = (getattr(company, "email_letterhead_signature", "") or "").strip()
    if sig_raw and context:
        sig_raw = render_template_content(sig_raw, context)
    signature_html = ""
    if sig_raw:
        sig_fragment = _format_email_body_fragment(sig_raw)
        signature_html = (
            f'<div style="margin-top:24px;padding-top:16px;border-top:1px solid #EEE8DC;'
            f'font-family:system-ui,-apple-system,sans-serif;font-size:13.5px;color:#4A4540;line-height:1.6;">'
            f'{sig_fragment}</div>'
        )

    custom_footer = (getattr(company, "email_letterhead_footer", "") or "").strip()
    if custom_footer:
        footer_fragment = _format_email_body_fragment(custom_footer)
    else:
        footer_parts = [p for p in [_format_company_address(company), company_email, company_website] if p]
        footer_fragment = html.escape(" · ".join(footer_parts)) if footer_parts else company_name

    formatted_body = _format_email_body_fragment(raw)
    return (
        f'<div data-lumeo-letterpad="1" style="margin:0;padding:24px 12px;background:#F5F2EB;">'
        f'<table width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:640px;margin:0 auto;background:#FFFFFF;border:1px solid #E5DFD3;border-radius:10px;overflow:hidden;">'
        f'{header_html}'
        f'<tr><td style="padding:28px 30px;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;font-size:14.5px;line-height:1.65;color:#231F1B;">'
        f'{formatted_body}'
        f'{signature_html}'
        f'</td></tr>'
        f'<tr><td style="background:#FAF7F1;padding:16px 30px;border-top:1px solid #EAE4D8;font-family:system-ui,-apple-system,sans-serif;font-size:11.5px;color:#7A736A;line-height:1.5;text-align:center;">'
        f'{footer_fragment}'
        f'</td></tr>'
        f'</table>'
        f'</div>'
    )


def send_crm_email(
    *,
    company,
    subject_template="",
    body_template="",
    email_template=None,
    lead=None,
    customer=None,
    deal=None,
    project=None,
    to_email="",
    actor_user=None,
    use_letterhead=None,
    base_url=None,
):
    if not to_email:
        if lead is not None:
            to_email = lead.email
        elif customer is not None:
            to_email = customer.email

    if not to_email:
        raise ValueError("Recipient email is required.")

    subject_source = subject_template or getattr(email_template, "subject", "")
    body_source = body_template or getattr(email_template, "body_content", "")

    if not subject_source:
        raise ValueError("Subject is required.")
    if not body_source:
        raise ValueError("Email body is required.")

    context = build_template_context(
        company=company,
        actor_user=actor_user,
        lead=lead,
        customer=customer,
        deal=deal,
    )
    parsed_subject = render_template_content(subject_source, context)
    parsed_body = render_template_content(body_source, context)

    should_wrap = getattr(company, "email_letterhead_enabled", False) if use_letterhead is None else bool(use_letterhead)
    if should_wrap:
        parsed_body = wrap_with_letterpad(
            company=company,
            body_html=parsed_body,
            context=context,
            base_url=base_url,
        )

    connection, from_email = get_company_email_connection(company)
    email = DjangoEmailMessage(
        subject=parsed_subject,
        body=parsed_body,
        from_email=from_email,
        to=[to_email],
        connection=connection,
    )
    email.content_subtype = "html"
    email.send(fail_silently=False)

    current_time = timezone.now()
    account = None
    if actor_user is not None:
        account = EmailAccount.objects.filter(user=actor_user, is_active=True).first()

    if account:
        EmailMessage.objects.create(
            company=company,
            account=account,
            lead=lead,
            customer=customer,
            deal=deal,
            project=project,
            message_id=str(uuid.uuid4()),
            thread_id=str(uuid.uuid4()),
            direction=EmailMessage.Direction.OUTBOUND,
            from_address=from_email,
            to_addresses=[to_email],
            subject=parsed_subject,
            body_html=parsed_body,
            body_text=parsed_body,
            is_read=True,
            received_at=current_time,
        )
    elif lead or customer or deal:
        Activity.objects.create(
            company=company,
            lead=lead,
            customer=customer,
            deal=deal,
            activity_type=Activity.ActivityType.EMAIL,
            description=f"Subject: {parsed_subject}\n\n{parsed_body}",
            created_by=actor_user,
        )

    return {
        "subject": parsed_subject,
        "body": parsed_body,
        "to_email": to_email,
        "from_email": from_email,
    }
