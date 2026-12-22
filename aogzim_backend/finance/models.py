"""
An event's own books: the money that comes in besides registration fees, and
what is spent putting the event on.

Four things, each with one job:

- **Collection** — what was gathered at one service: freewill, tithes,
  fundraising and the rest, in whatever tenders were put in the bag.
- **Donation** — a gift from a named giver, money or goods, with a receipt
  number to give them.
- **BudgetLine** — something the event needs to pay for. Proposed, then
  approved or rejected by someone with the authority to commit the money.
- **Payout** — money actually paid out against an approved line. Never more
  than was approved.

Rules that hold across all of them:

- **Nothing is deleted.** A mistake is voided, with a reason and who voided
  it. A treasurer reconciling a bag of cash afterwards needs to see the wrong
  entry as well as the right one.
- **Two people.** Whoever records a collection cannot be the one who verifies
  it, and whoever proposes a budget line cannot approve it. Church money is
  counted by two; the system holds to that rather than trusting it.
- **No exchange rates.** Amounts are kept and totalled in the tender they were
  given in. A US-dollar total that quietly converted rand and ZiG at some rate
  would be a number nobody could check against the cash.
"""

import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q, Sum


def tenders():
    """The tenders money is counted in, as (code, label) pairs."""
    return [tuple(pair) for pair in settings.FINANCE_TENDERS]


def tender_codes():
    return [code for code, _label in tenders()]


class Voidable(models.Model):
    """A record that is corrected by voiding, never by deletion."""

    voided_at = models.DateTimeField(null=True, blank=True)
    voided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    void_reason = models.CharField(max_length=300, blank=True)

    class Meta:
        abstract = True

    @property
    def is_void(self):
        return self.voided_at is not None


class LiveQuerySet(models.QuerySet):
    def live(self):
        return self.filter(voided_at__isnull=True)


# --------------------------------------------------------------- collections --


class Collection(Voidable):
    class Session(models.TextChoices):
        MORNING = "morning", "Morning service"
        AFTERNOON = "afternoon", "Afternoon service"
        EVENING = "evening", "Evening service"
        OTHER = "other", "Other"

    class Kind(models.TextChoices):
        FREEWILL = "freewill", "Freewill offering"
        TITHES = "tithes", "Tithes"
        FUNDRAISING = "fundraising", "Fundraising"
        FINMOB = "finmob", "Finmob"
        BAGS = "bags", "Bags"
        SPECIAL = "special", "Special fund"
        OTHER = "other", "Other"

    event = models.ForeignKey(
        "events.Event", on_delete=models.PROTECT, related_name="collections"
    )
    day = models.DateField()
    session = models.CharField(max_length=12, choices=Session)
    kind = models.CharField(max_length=12, choices=Kind)
    note = models.CharField(max_length=300, blank=True)
    counted_by = models.CharField(
        max_length=200,
        blank=True,
        help_text="The people who counted it, as written on the count sheet.",
    )

    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    recorded_at = models.DateTimeField(auto_now_add=True)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    verified_at = models.DateTimeField(null=True, blank=True)

    # Made by the device, so a submit retried over a bad connection records
    # one collection, not two.
    client_id = models.UUIDField(unique=True, default=uuid.uuid4)

    objects = LiveQuerySet.as_manager()

    class Meta:
        ordering = ["-day", "-recorded_at"]
        indexes = [models.Index(fields=["event", "day"])]

    def __str__(self):
        return f"{self.get_kind_display()} — {self.day} {self.get_session_display()}"


class CollectionAmount(models.Model):
    collection = models.ForeignKey(Collection, on_delete=models.CASCADE, related_name="amounts")
    tender = models.CharField(max_length=8)
    amount = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["collection", "tender"], name="one_amount_per_tender"),
            models.CheckConstraint(condition=Q(amount__gt=0), name="collection_amount_positive"),
        ]


# ----------------------------------------------------------------- donations --


class Donation(Voidable):
    class Kind(models.TextChoices):
        MONEY = "money", "Money"
        GOODS = "goods", "Goods or services"

    event = models.ForeignKey("events.Event", on_delete=models.PROTECT, related_name="donations")
    receipt_no = models.CharField(max_length=24, editable=False)
    kind = models.CharField(max_length=8, choices=Kind)

    donor_name = models.CharField(max_length=150)
    donor_phone = models.CharField(max_length=30, blank=True)
    description = models.CharField(
        max_length=300, help_text="What was given: 'Cash', '20 × 10 kg rice', 'Sound for Saturday'."
    )
    instructions = models.CharField(
        max_length=300, blank=True, help_text="Anything the giver asked: what it is for, how to use it."
    )
    # For money, what was given. For goods, the giver's or the treasurer's
    # estimate of the value, if anyone made one — it is reported separately and
    # never added to the cash.
    amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    tender = models.CharField(max_length=8, blank=True)

    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    recorded_at = models.DateTimeField(auto_now_add=True)
    client_id = models.UUIDField(unique=True, default=uuid.uuid4)

    objects = LiveQuerySet.as_manager()

    class Meta:
        ordering = ["-recorded_at"]
        constraints = [
            models.UniqueConstraint(fields=["event", "receipt_no"], name="one_receipt_number"),
        ]

    def __str__(self):
        return f"{self.receipt_no} {self.donor_name}"


# -------------------------------------------------------------------- budget --


class BudgetLine(Voidable):
    class Category(models.TextChoices):
        CATERING = "catering", "Food and catering"
        ACCOMMODATION = "accommodation", "Accommodation"
        TRANSPORT = "transport", "Transport"
        VENUE = "venue", "Venue and grounds"
        SOUND = "sound", "Sound and stage"
        PRINTING = "printing", "Printing and publicity"
        GUESTS = "guests", "Speakers and guests"
        SECURITY = "security", "Security and first aid"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        PROPOSED = "proposed", "Proposed"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    event = models.ForeignKey(
        "events.Event", on_delete=models.PROTECT, related_name="budget_lines"
    )
    category = models.CharField(max_length=16, choices=Category)
    description = models.CharField(max_length=200)
    supplier = models.CharField(max_length=150, blank=True)
    quantity = models.DecimalField(max_digits=10, decimal_places=2, default=1)
    unit = models.CharField(max_length=20, blank=True, help_text="kg, litres, bags, days…")
    unit_cost = models.DecimalField(max_digits=12, decimal_places=2)
    tender = models.CharField(max_length=8)
    # Stored, not computed on the fly: it is what was approved, and what
    # payouts are held to.
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    note = models.CharField(max_length=300, blank=True)

    status = models.CharField(
        max_length=10, choices=Status, default=Status.PROPOSED, db_index=True
    )
    proposed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    proposed_at = models.DateTimeField(auto_now_add=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.CharField(max_length=300, blank=True)

    objects = LiveQuerySet.as_manager()

    class Meta:
        ordering = ["category", "proposed_at"]
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="budget_amount_positive"),
        ]

    def __str__(self):
        return f"{self.description} ({self.tender} {self.amount})"

    def paid(self):
        return self.payouts.live().aggregate(total=Sum("amount"))["total"] or 0


class Payout(Voidable):
    class Method(models.TextChoices):
        CASH = "cash", "Cash"
        BANK = "bank", "Bank transfer"
        MOBILE = "mobile", "Mobile money"

    line = models.ForeignKey(BudgetLine, on_delete=models.PROTECT, related_name="payouts")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    method = models.CharField(max_length=8, choices=Method)
    paid_to = models.CharField(max_length=150)
    reference = models.CharField(
        max_length=100, blank=True, help_text="Receipt, invoice or transfer number."
    )
    paid_on = models.DateField()

    paid_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    recorded_at = models.DateTimeField(auto_now_add=True)
    client_id = models.UUIDField(unique=True, default=uuid.uuid4)

    objects = LiveQuerySet.as_manager()

    class Meta:
        ordering = ["-paid_on", "-recorded_at"]
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="payout_amount_positive"),
        ]

    def __str__(self):
        return f"{self.line.tender} {self.amount} to {self.paid_to}"


# ------------------------------------------------------------------- targets --


class BudgetTarget(models.Model):
    """
    What the event set out to raise and to spend, per tender — the yardstick the
    budget lines (projected) and payouts (actual) are measured against. Set
    before the event, and changed only with a record of what it was.
    """

    event = models.ForeignKey("events.Event", on_delete=models.PROTECT, related_name="budget_targets")
    tender = models.CharField(max_length=8)
    income = models.DecimalField(
        max_digits=12, decimal_places=2, default=0, help_text="What the event aims to bring in."
    )
    spend = models.DecimalField(
        max_digits=12, decimal_places=2, default=0, help_text="What the event aims to spend, at most."
    )
    set_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    set_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["event", "tender"]
        constraints = [
            models.UniqueConstraint(fields=["event", "tender"], name="one_budget_target_per_tender"),
            models.CheckConstraint(
                condition=Q(income__gte=0) & Q(spend__gte=0), name="budget_target_not_negative"
            ),
        ]

    def __str__(self):
        return f"{self.event} {self.tender}: in {self.income}, out {self.spend}"
