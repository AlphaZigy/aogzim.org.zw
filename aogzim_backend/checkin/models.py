"""
Arrival at the gate.

One row per person per day they came in. A three-day convention has three
rows for somebody who came every day, which is what lets the attendance report
say how many were there on Saturday, not only how many ever turned up.

Every scan carries a `client_id` the device makes up. A gate phone that loses
its connection keeps scanning and uploads later, and an upload that is retried
— because the reply was lost, not the request — must not count anybody twice.
The client id is what makes the second upload of the same scan a no-op.

A mistaken check-in is undone, not deleted: the row stays, with who undid it
and when, because "who let this person in" is a question somebody asks after
an incident.
"""

from django.conf import settings
from django.db import models


class CheckIn(models.Model):
    class Method(models.TextChoices):
        SCAN = "scan", "QR scan"
        MANUAL = "manual", "Found by name"

    event = models.ForeignKey(
        "events.Event", on_delete=models.PROTECT, related_name="checkins"
    )
    registration = models.ForeignKey(
        "registrations.Registration", on_delete=models.PROTECT, related_name="checkins"
    )
    day = models.DateField(db_index=True, help_text="The event day this arrival counts for.")
    scanned_at = models.DateTimeField(
        help_text="When the gate saw them — the device's time, which for an "
        "offline scan is earlier than when the server heard of it."
    )
    recorded_at = models.DateTimeField(auto_now_add=True)
    checked_in_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    method = models.CharField(max_length=10, choices=Method, default=Method.SCAN)
    client_id = models.UUIDField(unique=True)

    undone_at = models.DateTimeField(null=True, blank=True)
    undone_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )

    class Meta:
        ordering = ["-scanned_at"]
        indexes = [models.Index(fields=["event", "day"])]

    def __str__(self):
        return f"{self.registration.reference} on {self.day}"

    @property
    def is_live(self):
        return self.undone_at is None
