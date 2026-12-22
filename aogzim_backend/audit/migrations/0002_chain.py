"""
Chains the audit log.

Adds the sequence number and hashes, then numbers and hashes the entries that
already exist, oldest first, with the key in the environment at the time this
runs. That key must then stay the same: see AUDIT_CHAIN_KEY in settings.
"""

import django.utils.timezone
from django.db import migrations, models


def chain_existing(apps, schema_editor):
    from audit.chain import GENESIS, digest, plain_json

    AuditLog = apps.get_model("audit", "AuditLog")
    previous = GENESIS
    for seq, entry in enumerate(AuditLog.objects.order_by("created_at", "id").iterator(), start=1):
        entry.seq = seq
        entry.actor_ref = str(entry.actor_id) if entry.actor_id else ""
        entry.event_ref = str(entry.event_id) if entry.event_id else ""
        entry.changes = plain_json(entry.changes)
        entry.prev_hash = previous
        entry.hash = digest(previous, entry)
        # The historical model has none of the live model's refusal to save
        # an existing row, which is what lets this run once.
        entry.save(update_fields=["seq", "actor_ref", "event_ref", "changes", "prev_hash", "hash"])
        previous = entry.hash


class Migration(migrations.Migration):
    dependencies = [
        ("audit", "0001_initial"),
    ]

    operations = [
        migrations.AlterModelOptions(
            name="auditlog",
            options={"ordering": ["-seq"], "verbose_name": "audit entry", "verbose_name_plural": "audit log"},
        ),
        migrations.AlterField(
            model_name="auditlog",
            name="created_at",
            field=models.DateTimeField(db_index=True, default=django.utils.timezone.now),
        ),
        migrations.AddField(
            model_name="auditlog",
            name="actor_ref",
            field=models.CharField(
                blank=True,
                help_text="The actor's id as text: kept, and hashed, when the account is gone.",
                max_length=40,
            ),
        ),
        migrations.AddField(
            model_name="auditlog",
            name="event_ref",
            field=models.CharField(blank=True, max_length=40),
        ),
        migrations.AddField(
            model_name="auditlog",
            name="seq",
            field=models.PositiveBigIntegerField(editable=False, null=True),
        ),
        migrations.AddField(
            model_name="auditlog",
            name="prev_hash",
            field=models.CharField(default="", editable=False, max_length=64),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="auditlog",
            name="hash",
            field=models.CharField(editable=False, max_length=64, null=True),
        ),
        migrations.RunPython(chain_existing, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="auditlog",
            name="seq",
            field=models.PositiveBigIntegerField(editable=False, unique=True),
        ),
        migrations.AlterField(
            model_name="auditlog",
            name="hash",
            field=models.CharField(editable=False, max_length=64, unique=True),
        ),
    ]
