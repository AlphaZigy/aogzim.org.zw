"""
The church's contacts directory: the suppliers, venues, speakers, drivers and
caterers the events team goes back to year after year.

Kept once, church-wide, so the number for the bus company is not in one
person's phone, and a new events team member starts with what the last one
knew — including a note on how it went last time.

Entries are archived, never deleted: a supplier named in last year's books
must still be findable.
"""

from django.conf import settings
from django.db import models


class Entry(models.Model):
    class Kind(models.TextChoices):
        SUPPLIER = "supplier", "Supplier"
        CATERER = "caterer", "Caterer"
        VENUE = "venue", "Venue"
        TRANSPORT = "transport", "Transport"
        SOUND = "sound", "Sound and stage"
        PRINTING = "printing", "Printing"
        SPEAKER = "speaker", "Speaker or guest"
        SECURITY = "security", "Security and first aid"
        CHURCH = "church", "Church contact"
        OTHER = "other", "Other"

    name = models.CharField(max_length=150, help_text="The person, or the business.")
    organisation = models.CharField(max_length=150, blank=True)
    kind = models.CharField(max_length=12, choices=Kind, default=Kind.SUPPLIER)
    phone = models.CharField(max_length=40, blank=True)
    whatsapp = models.CharField(max_length=40, blank=True)
    email = models.EmailField(blank=True)
    town = models.CharField(max_length=100, blank=True)
    region = models.ForeignKey(
        "org.Region", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    services = models.CharField(
        max_length=300, blank=True, help_text="What they provide: 65-seater buses, sadza for 500…"
    )
    notes = models.TextField(blank=True, help_text="How it went, prices last time, who to ask for.")
    is_active = models.BooleanField(default=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "entries"
        indexes = [models.Index(fields=["is_active", "kind"])]

    def __str__(self):
        return f"{self.name} ({self.organisation})" if self.organisation else self.name
