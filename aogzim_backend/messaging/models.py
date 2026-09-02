from django.db import models


class InboundMessage(models.Model):
    """
    A WhatsApp message someone sent us.

    Recorded rather than only auto-answered: a reply is the one moment a tester
    tells you something unprompted — that the link failed, that they want off
    the list — and an auto-reply alone would swallow it.
    """

    channel = models.CharField(max_length=20, default="whatsapp")
    from_number = models.CharField(max_length=40, db_index=True)
    to_number = models.CharField(max_length=40, blank=True)
    body = models.TextField(blank=True)
    message_sid = models.CharField(max_length=64, blank=True, db_index=True)
    profile_name = models.CharField(max_length=120, blank=True)
    received_at = models.DateTimeField(auto_now_add=True, db_index=True)
    handled = models.BooleanField(default=False, help_text="Tick once someone has dealt with it.")

    class Meta:
        ordering = ["-received_at"]

    def __str__(self):
        return f"{self.from_number}: {self.body[:40]}"

    @property
    def tester(self):
        """The signup this number belongs to, if we know it."""
        from hymnal.models import TesterSignup

        return TesterSignup.objects.filter(phone=self.from_number).first()


class OutboundMessage(models.Model):
    """
    A message we handed to Twilio, and what became of it.

    Twilio's API returns the moment it accepts a message, with status `queued`.
    Delivery happens afterwards and can fail for reasons the send call cannot
    know — the number is not on WhatsApp, the 24-hour window is closed, the
    template was not approved. Without this row those failures are invisible:
    the admin says "sent" and the recipient never hears anything.
    """

    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        SENT = "sent", "Sent"
        DELIVERED = "delivered", "Delivered"
        READ = "read", "Read"
        UNDELIVERED = "undelivered", "Undelivered"
        FAILED = "failed", "Failed"

    channel = models.CharField(max_length=20, default="whatsapp")
    to_number = models.CharField(max_length=40, db_index=True)
    body = models.TextField(blank=True)
    message_sid = models.CharField(max_length=64, unique=True, db_index=True)
    status = models.CharField(max_length=20, default=Status.QUEUED, db_index=True)
    error_code = models.CharField(max_length=20, blank=True)
    error_message = models.TextField(blank=True)
    purpose = models.CharField(max_length=40, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.to_number} · {self.status}"

    @property
    def arrived(self):
        return self.status in {self.Status.DELIVERED, self.Status.READ}

    @property
    def gave_up(self):
        return self.status in {self.Status.FAILED, self.Status.UNDELIVERED}
