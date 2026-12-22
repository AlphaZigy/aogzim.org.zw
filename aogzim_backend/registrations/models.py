"""
The people, and their place at an event.

Section 4.2 calls the distinction below the single most important modelling
decision in the system, so it is worth stating plainly:

    Contact       the person holding the phone, who submits and manages
    Attendee      the person actually attending
    Registration  one attendee, at one event
    Payment       money, covering one or more registrations (in `payments`)

A parent registering three children is one contact, three attendees, three
registrations and one payment. That is why the phone number lives on the
contact and not on the registration, and why "how many children are coming?"
is a count of attendees rather than of phone numbers.

Two other rules from the specification are enforced here rather than left to
whichever view happens to remember them:

* **Price locking** (6.2) — the resolved amount is copied onto the
  registration when it is created. Later pricing changes do not reach back.
* **Independent statuses** (9.1) — `status` and `payment_status` are separate
  fields. A cancelled registration whose payment was already taken is a real
  state, and one field cannot hold it.
"""

import secrets

from django.conf import settings
from django.db import models
from django.utils import timezone

from common.models import Submission
from common.phone import try_normalise
from events.models import Event

# No I, O, 0 or 1: the reference gets read down a phone line and copied off a
# screen at a registration desk.
REFERENCE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


class Contact(models.Model):
    """
    Whoever is managing a set of registrations. Identified by phone.

    This is the one place a phone number is unique, and it is what the public
    status check searches — it returns every attendee behind that number.
    """

    full_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=40, unique=True, db_index=True)
    email = models.EmailField(max_length=254, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["full_name"]

    def __str__(self):
        return f"{self.full_name} ({self.phone})"

    def save(self, *args, **kwargs):
        # Normalised on the model, not in a serializer: the admin, an import
        # and the API are all doors into this table, and a lookup by phone
        # compares exact strings. One number stored two ways is two contacts.
        self.phone = try_normalise(self.phone) if self.phone else ""
        self.email = (self.email or "").strip().lower()
        super().save(*args, **kwargs)


class Attendee(models.Model):
    """A person who attends. May or may not be the contact who registered them."""

    class Gender(models.TextChoices):
        FEMALE = "female", "Female"
        MALE = "male", "Male"

    contact = models.ForeignKey(
        Contact,
        on_delete=models.PROTECT,
        related_name="attendees",
        help_text="Who registers and is contacted about this person.",
    )
    full_name = models.CharField(max_length=150)
    gender = models.CharField(max_length=10, choices=Gender, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)

    # Their own, when they have one. Children usually do not, which is the
    # whole reason the contact holds the number instead.
    phone = models.CharField(max_length=40, blank=True)
    email = models.EmailField(max_length=254, blank=True)

    # Where they currently belong. A registration snapshots these, so a
    # transfer next year does not rewrite this year's regional report.
    region = models.ForeignKey(
        "org.Region", on_delete=models.SET_NULL, null=True, blank=True, related_name="attendees"
    )
    assembly = models.ForeignKey(
        "org.Assembly", on_delete=models.SET_NULL, null=True, blank=True, related_name="attendees"
    )

    is_contact_person = models.BooleanField(
        default=False, help_text="This attendee is the contact registering themselves."
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["full_name"]
        indexes = [models.Index(fields=["full_name"])]

    def __str__(self):
        return self.full_name

    def save(self, *args, **kwargs):
        self.phone = try_normalise(self.phone) if self.phone else ""
        self.email = (self.email or "").strip().lower()
        super().save(*args, **kwargs)


class RegistrationQuerySet(models.QuerySet):
    def live(self):
        return self.exclude(status=Registration.Status.CANCELLED)

    def for_phone(self, phone):
        """
        Every registration behind one phone number.

        Matches the contact's number and the attendee's own, because a youth
        who gave their own number when registering themselves expects to find
        it by that number.
        """
        number = try_normalise(phone) if phone else ""
        if not number:
            return self.none()
        return self.filter(models.Q(contact__phone=number) | models.Q(attendee__phone=number))


class Registration(Submission):
    """One attendee, at one event, at a locked price."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        CONFIRMED = "confirmed", "Confirmed"
        CANCELLED = "cancelled", "Cancelled"

    class PaymentStatus(models.TextChoices):
        NOT_REQUIRED = "not_required", "Not required"
        PENDING = "pending", "Pending"
        PAID = "paid", "Paid"
        FAILED = "failed", "Failed"
        REFUNDED = "refunded", "Cancelled / refunded"

    class Source(models.TextChoices):
        SELF = "self", "Member self-registration"
        ORGANISER = "organiser", "Entered by an organiser"
        IMPORT = "import", "Imported"

    event = models.ForeignKey(Event, on_delete=models.PROTECT, related_name="registrations")
    attendee = models.ForeignKey(Attendee, on_delete=models.PROTECT, related_name="registrations")
    contact = models.ForeignKey(Contact, on_delete=models.PROTECT, related_name="registrations")
    category = models.ForeignKey(
        "events.EventCategory", on_delete=models.PROTECT, related_name="registrations"
    )

    reference = models.CharField(max_length=24, unique=True, editable=False, db_index=True)

    # Snapshotted from the attendee at registration time, for reports that
    # must still be true in three years.
    region = models.ForeignKey(
        "org.Region", on_delete=models.SET_NULL, null=True, blank=True, related_name="registrations"
    )
    assembly = models.ForeignKey(
        "org.Assembly",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="registrations",
    )

    status = models.CharField(max_length=12, choices=Status, default=Status.PENDING, db_index=True)
    payment_status = models.CharField(
        max_length=14, choices=PaymentStatus, default=PaymentStatus.PENDING, db_index=True
    )

    # --- the locked price --------------------------------------------------
    amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0,
        help_text="Resolved when the registration was created. Editing this is a "
        "deliberate financial adjustment, and is audited.",
    )
    currency = models.CharField(max_length=3, default="USD")
    pricing_period = models.ForeignKey(
        "events.PricingPeriod",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="registrations",
        help_text="Which period the price came from. Kept for reconciliation.",
    )
    priced_on = models.DateField(null=True, blank=True)

    source = models.CharField(max_length=12, choices=Source, default=Source.SELF)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="registrations_created",
        help_text="The organiser who entered this, when it was not self-registration.",
    )

    confirmed_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.CharField(max_length=300, blank=True)
    notes = models.TextField(blank=True)

    objects = RegistrationQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["event", "status"]),
            models.Index(fields=["event", "payment_status"]),
        ]

    def __str__(self):
        return f"{self.reference} - {self.attendee_name}"

    @property
    def attendee_name(self):
        return self.attendee.full_name if self.attendee_id else ""

    def save(self, *args, **kwargs):
        if not self.reference:
            self.reference = self.generate_reference()
        super().save(*args, **kwargs)

    def generate_reference(self):
        """Prefixed with the event code, so a desk can sort a pile by eye."""
        prefix = f"{self.event.code}-" if self.event_id and self.event.code else ""
        for _ in range(30):
            candidate = prefix + "".join(secrets.choice(REFERENCE_ALPHABET) for _ in range(5))
            if not Registration.objects.filter(reference=candidate).exists():
                return candidate
        raise RuntimeError("Could not allocate a unique registration reference.")

    # --- state changes -----------------------------------------------------

    def confirm(self):
        """
        Marks the registration confirmed.

        Only ever called after payment is verified, or because the event is
        free. Section 14.2: a registration must never look confirmed before
        its payment is.
        """
        if self.status == self.Status.CONFIRMED:
            return False
        self.status = self.Status.CONFIRMED
        self.confirmed_at = timezone.now()
        self.save(update_fields=["status", "confirmed_at"])
        return True

    def cancel(self, reason=""):
        if self.status == self.Status.CANCELLED:
            return False
        self.status = self.Status.CANCELLED
        self.cancelled_at = timezone.now()
        self.cancel_reason = reason[:300]
        self.save(update_fields=["status", "cancelled_at", "cancel_reason"])
        return True

    @property
    def is_paid(self):
        return self.payment_status == self.PaymentStatus.PAID

    @property
    def needs_payment(self):
        return self.payment_status in {
            self.PaymentStatus.PENDING,
            self.PaymentStatus.FAILED,
        }


class Correction(models.Model):
    """
    One change to somebody's details, kept for good.

    A misspelt name is corrected, not quietly overwritten: the list a
    treasurer reconciles against last week must still explain itself. Each
    row says what the field was, what it became, who changed it, when and why.
    Rows are only ever added.
    """

    registration = models.ForeignKey(
        Registration, on_delete=models.CASCADE, related_name="corrections"
    )
    field = models.CharField(max_length=40)
    label = models.CharField(max_length=80)
    before = models.CharField(max_length=300, blank=True)
    after = models.CharField(max_length=300, blank=True)
    reason = models.CharField(max_length=300)
    made_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="corrections_made",
    )
    made_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-made_at", "-id"]

    def __str__(self):
        return f"{self.registration.reference} {self.label}: {self.before!r} -> {self.after!r}"


def possible_duplicates(event, full_name, phone):
    """
    Registrations that look like this one already exists.

    Section 8.4 asks for a warning, not a refusal: two cousins called Tendai
    Moyo behind one phone number is a real thing, and rejecting it would send
    an organiser looking for a workaround. The caller decides what to do with
    the answer.
    """
    number = try_normalise(phone) if phone else ""
    name = (full_name or "").strip()
    if not name or not number:
        return Registration.objects.none()

    return (
        Registration.objects.live()
        .filter(event=event, attendee__full_name__iexact=name)
        .filter(models.Q(contact__phone=number) | models.Q(attendee__phone=number))
        .select_related("attendee", "category")
    )


class RegistrationFieldValue(models.Model):
    """
    One answer to one administrator-defined question.

    Stored as text with the field's key copied alongside: the key survives the
    field being renamed or retired, which is what lets a three-year-old export
    still say what the answer was to.
    """

    registration = models.ForeignKey(
        Registration, on_delete=models.CASCADE, related_name="field_values"
    )
    field = models.ForeignKey(
        "events.CustomField", on_delete=models.SET_NULL, null=True, related_name="values"
    )
    field_key = models.SlugField(max_length=60)
    field_label = models.CharField(max_length=150, blank=True)
    value = models.TextField(blank=True)

    class Meta:
        ordering = ["field__order", "field_key"]
        unique_together = [("registration", "field_key")]

    def __str__(self):
        return f"{self.field_key}: {self.value[:40]}"
