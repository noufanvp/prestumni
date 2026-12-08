import re
import secrets

from django.db import migrations


def _normalize_batch(value):
    raw = (value or "").strip()
    if not raw:
        return ""
    cleaned = raw.replace("–", "-").replace("—", "-")
    year_range = re.search(r"(19\d{2}|20\d{2})\s*-\s*(19\d{2}|20\d{2})", cleaned)
    if year_range:
        return f"{year_range.group(1)}-{year_range.group(2)}"
    single_year = re.search(r"(19\d{2}|20\d{2})", cleaned)
    if single_year:
        return single_year.group(1)
    return re.sub(r"^(pps\s*)?batch\s*", "", cleaned, flags=re.IGNORECASE).strip().lower()


def backfill_reunions(apps, schema_editor):
    Event = apps.get_model("portal", "Event")
    ChatGroup = apps.get_model("portal", "ChatGroup")
    for event in Event.objects.filter(category="reunion"):
        changed = False
        if not event.qr_token:
            token = secrets.token_urlsafe(24)
            while Event.objects.filter(qr_token=token).exists():
                token = secrets.token_urlsafe(24)
            event.qr_token = token
            changed = True
        if not event.passing_out_year and event.batch:
            event.passing_out_year = _normalize_batch(event.batch)
            changed = True
        if not event.batch_group_id:
            key = _normalize_batch(event.passing_out_year or event.batch)
            if key:
                matched_group = ChatGroup.objects.filter(
                    group_type="batch",
                    batch_year__iexact=key,
                ).first()
                if matched_group:
                    event.batch_group_id = matched_group.id
                    changed = True
        if changed:
            event.save()


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("portal", "0011_auto_20261208_1139"),
    ]

    operations = [
        migrations.RunPython(backfill_reunions, noop_reverse),
    ]
