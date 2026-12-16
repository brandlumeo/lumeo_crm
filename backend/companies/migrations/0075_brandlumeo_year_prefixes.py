from django.db import migrations


def configure_brandlumeo_year_prefixes(apps, schema_editor):
    Company = apps.get_model("companies", "Company")
    InvoiceSettings = apps.get_model("companies", "InvoiceSettings")

    target = Company.objects.filter(name__iexact="BRANDLUMEO MARKETING LLP").first()
    if target is None:
        target = Company.objects.filter(name__icontains="brandlumeo marketing").first()
    if target is None:
        matches = list(Company.objects.filter(slug__icontains="brandlumeo")[:2])
        if len(matches) == 1:
            target = matches[0]
    if target is None:
        return

    settings_obj, _ = InvoiceSettings.objects.get_or_create(company=target)
    settings_obj.invoice_prefix = "INV-{YYYY}"
    settings_obj.invoice_separator = ""
    settings_obj.invoice_digits = 4
    settings_obj.estimate_prefix = "QUO-{YYYY}"
    settings_obj.estimate_separator = ""
    settings_obj.estimate_digits = 4
    settings_obj.save(
        update_fields=[
            "invoice_prefix",
            "invoice_separator",
            "invoice_digits",
            "estimate_prefix",
            "estimate_separator",
            "estimate_digits",
        ]
    )


class Migration(migrations.Migration):
    dependencies = [
        ("companies", "0074_allow_blank_invoice_setting_separators"),
    ]

    operations = [
        migrations.RunPython(configure_brandlumeo_year_prefixes, migrations.RunPython.noop),
    ]

