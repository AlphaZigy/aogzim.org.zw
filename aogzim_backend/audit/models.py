"""
Who did what, when.

Section 11.3 makes two demands of this table. It must answer the question in a
sentence a treasurer can read —

    2026-09-01 15:02  Sarah (Admin) changed NYC 2026 Youth price $15 -> $20

— and it must not be casually editable or deletable. The second is enforced in
three places, because one is not enough: `save()` refuses to rewrite an
existing row, `delete()` refuses outright, and the admin exposes no change or
delete permission. A determined superuser with a database shell can still do
what they like; the point is that nothing in the application's ordinary
operation can quietly tidy the record away.

The actor's name is copied onto the row. Users get disabled and occasionally
deleted, and an audit trail that reads "None changed the Youth price" is worth
very little.
"""

from django.conf import settings
from django.db import models


class AuditLog(models.Model):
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
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "audit entry"
        verbose_name_plural = "audit log"
        indexes = [
            models.Index(fields=["event", "-created_at"]),
            models.Index(fields=["actor", "-created_at"]),
        ]

    def __str__(self):
        return f"{self.created_at:%Y-%m-%d %H:%M}  {self.actor_label}: {self.summary}"

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise ValueError("Audit entries are written once and never edited.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Audit entries are not deletable.")
