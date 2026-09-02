import secrets

from django.db import models
from django.utils import timezone

from common.models import Submission
from common.phone import try_normalise

# No I, O, 0 or 1 — the reference gets read aloud down a phone line and copied
# off a screen at a registration desk.
REFERENCE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


class Event(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft — hidden from the website"
        OPEN = "open", "Open for registration"
        CLOSED = "closed", "Closed"

    slug = models.SlugField(max_length=80, unique=True)
    title = models.CharField(max_length=200)
    subtitle = models.CharField(max_length=300, blank=True)
    description = models.TextField(blank=True)
    venue = models.CharField(max_length=300, blank=True)

    starts_on = models.DateField(null=True, blank=True)
    ends_on = models.DateField(null=True, blank=True)
    registration_opens = models.DateTimeField(null=True, blank=True)
    registration_closes = models.DateTimeField(null=True, blank=True)

    status = models.CharField(max_length=10, choices=Status, default=Status.DRAFT, db_index=True)
    capacity = models.PositiveIntegerField(
        null=True, blank=True, help_text="Leave empty for no limit."
    )
    fee_note = models.CharField(
        max_length=300, blank=True, help_text="Free text, e.g. “$10 per delegate, payable on arrival”."
    )
    banner_image = models.ImageField(upload_to="events/", blank=True)

    # Which optional questions this event asks. Off by default so a one-day
    # gathering is not made to ask about arrival dates and accommodation.
    asks_accommodation = models.BooleanField(default=False)
    asks_travel_dates = models.BooleanField(default=False)
    asks_dietary = models.BooleanField(default=False)
    asks_medical = models.BooleanField(default=False)
    asks_emergency_contact = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-starts_on", "-created_at"]

    def __str__(self):
        return self.title

    @property
    def registration_count(self):
        return self.registrations.exclude(status=Registration.Status.CANCELLED).count()

    @property
    def is_full(self):
        return self.capacity is not None and self.registration_count >= self.capacity

    @property
    def registration_open(self):
        """Whether the form should accept a submission right now."""
        if self.status != self.Status.OPEN or self.is_full:
            return False
        now = timezone.now()
        if self.registration_opens and now < self.registration_opens:
            return False
        if self.registration_closes and now > self.registration_closes:
            return False
        return True

    @property
    def closed_reason(self):
        if self.status == self.Status.CLOSED:
            return "Registration for this event has closed."
        if self.status == self.Status.DRAFT:
            return "Registration has not opened yet."
        if self.is_full:
            return "This event is full."
        now = timezone.now()
        if self.registration_opens and now < self.registration_opens:
            return f"Registration opens on {self.registration_opens:%-d %B %Y}."
        if self.registration_closes and now > self.registration_closes:
            return "Registration for this event has closed."
        return ""


def make_reference():
    return "".join(secrets.choice(REFERENCE_ALPHABET) for _ in range(6))


class Registration(Submission):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        CONFIRMED = "confirmed", "Confirmed"
        CHECKED_IN = "checked_in", "Checked in"
        CANCELLED = "cancelled", "Cancelled"

    class Gender(models.TextChoices):
        FEMALE = "female", "Female"
        MALE = "male", "Male"

    class AgeGroup(models.TextChoices):
        CHILD = "child", "Under 13"
        TEEN = "teen", "13–17"
        YOUTH = "youth", "18–35"
        ADULT = "adult", "36–59"
        SENIOR = "senior", "60+"

    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="registrations")
    reference = models.CharField(max_length=12, unique=True, editable=False, db_index=True)

    full_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=40, db_index=True)
    email = models.EmailField(max_length=254, blank=True)
    gender = models.CharField(max_length=10, choices=Gender, blank=True)
    age_group = models.CharField(max_length=10, choices=AgeGroup, blank=True)

    assembly = models.CharField(max_length=150, blank=True, help_text="Local church / assembly.")
    region = models.CharField(max_length=80, blank=True)

    arrival_date = models.DateField(null=True, blank=True)
    departure_date = models.DateField(null=True, blank=True)
    accommodation_needed = models.BooleanField(default=False)
    dietary_needs = models.CharField(max_length=300, blank=True)
    medical_notes = models.TextField(blank=True)

    emergency_contact_name = models.CharField(max_length=150, blank=True)
    emergency_contact_phone = models.CharField(max_length=40, blank=True)

    status = models.CharField(max_length=12, choices=Status, default=Status.PENDING, db_index=True)
    checked_in_at = models.DateTimeField(null=True, blank=True)
    admin_notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        # One person, one place. The phone number is the only identifier every
        # registrant reliably has, and it is what the status lookup searches.
        unique_together = [("event", "phone")]

    def __str__(self):
        return f"{self.reference} · {self.full_name}"

    def save(self, *args, **kwargs):
        if not self.reference:
            self.reference = self.generate_reference()
        # Same reason as TesterSignup: the unique constraint and the status
        # lookup both compare exact strings, so every door has to store the
        # number the same way.
        self.phone = try_normalise(self.phone) if self.phone else ""
        super().save(*args, **kwargs)

    def generate_reference(self):
        """A code short enough to read out, unique enough not to collide."""
        for _ in range(20):
            candidate = make_reference()
            if not Registration.objects.filter(reference=candidate).exists():
                return candidate
        raise RuntimeError("Could not allocate a unique registration reference.")
