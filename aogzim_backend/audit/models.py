"""
Who did what, when.

Section 11.3 makes two demands of this table. It must answer the question in a
sentence a treasurer can read —

    2026-09-01 15:02  Sarah (Admin) changed NYC 2026 Youth price $15 -> $20

— and it must not be editable or deletable without it showing. `save()`
refuses to rewrite an existing row, `delete()` refuses outright, and the admin
exposes no change or delete permission. Past the application — a database
shell, a script — the entries are chained (see chain.py): each carries a keyed
hash of itself and of the one before, so an edited or deleted entry breaks the
chain where it was, and the system console says so.

The actor's name is copied onto the row. Users get disabled and occasionally
deleted, and an audit trail that reads "None changed the Youth price" is worth
very little.
"""

from django.conf import settings
from django.db import models
from django.utils import timezone


class AuditLog(models.Model):
    # The chain. Numbered from 1 with no gaps; see chain.py.
    seq = models.PositiveBigIntegerField(unique=True, editable=False)
    prev_hash = models.CharField(max_length=64, editable=False)
    hash = models.CharField(max_length=64, unique=True, editable=False)

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_entries",
    )
    actor_label = models.CharField(
        max_length=200,
        blank=True,
        help_text="The actor's name as it was at the time, so the entry still "
        "reads correctly if the account is later removed.",
    )
    actor_ref = models.CharField(
        max_length=40,
        blank=True,
        help_text="The actor's id as text: kept, and hashed, when the account is gone.",
    )

    action = models.CharField(
        max_length=60,
        db_index=True,
        help_text="A dotted verb, e.g. payments.record_cash or pricing.update.",
    )
    summary = models.CharField(
        max_length=300, help_text="One sentence, written for a person to read."
    )

    event = models.ForeignKey(
        "events.Event",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_entries",
    )
    event_ref = models.CharField(max_length=40, blank=True)
    target_type = models.CharField(max_length=60, blank=True)
    target_id = models.CharField(max_length=40, blank=True)
    target_label = models.CharField(max_length=200, blank=True)

    changes = models.JSONField(
        default=dict,
        blank=True,
        help_text='Field-level before and after, as {"field": [old, new]}.',
    )

    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)
    # Set by chain.append before hashing, not on save, so the hashed time and
    # the stored time are the same value.
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-seq"]
        verbose_name = "audit entry"
        verbose_name_plural = "audit log"
        indexes = [
            models.Index(fields=["event", "-created_at"]),
            models.Index(fields=["actor", "-created_at"]),
        ]

    def __str__(self):
        return f"#{self.seq}  {self.created_at:%Y-%m-%d %H:%M}  {self.actor_label}: {self.summary}"

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise ValueError("Audit entries are written once and never edited.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Audit entries are not deletable.")
