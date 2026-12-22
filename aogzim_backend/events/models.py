"""
Events and everything configured on them.

This replaces the earlier single-table events app. That version made
`(event, phone)` unique, which the specification rules out in section 4.2: a
parent registering three children shares one phone number between them. The
people side of the model now lives in `registrations`, and what is here is the
event and its configuration — categories, pricing periods and form fields.

Three ideas from the specification shape this module:

* **Two independent switches.** `is_active` says whether the event exists and
  can be managed; `registration_open` says whether members may register right
  now. An event can be active with registration closed (published, not yet
  open) or inactive and closed (last year's). One flag could not say that.
* **The member never types an amount.** Price is resolved from event, category
  and date by `resolve_price` below, and then locked onto the registration.
* **Fields are data.** Adding a T-shirt size question is an administrator
  filling in a form, never a developer editing a model.
"""

import re

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.text import slugify


# A year at the end of an event's name marks the edition, not the event.
YEAR_SUFFIX = re.compile('[\\s,\\-]*(?<!\\d)(?:19|20)\\d{2}\\s*$')


class Event(models.Model):
    code = models.CharField(
        max_length=20,
        unique=True,
        help_text="Short code used on references and reports, e.g. NYC26.",
    )
    slug = models.SlugField(max_length=110, unique=True, blank=True)
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)

    venue = models.CharField(max_length=300, blank=True)
    starts_on = models.DateField(null=True, blank=True)
    ends_on = models.DateField(null=True, blank=True)

    banner_image = models.ImageField(upload_to="events/", blank=True)

    # Which recurring event this is an instance of. "National Youth Convention
    # 2026" and "…2025" share the series `national-youth-convention`, which is
    # what lets a dashboard say "up 14% on the same point last year".
    #
    # Derived from the name on first save — the year is stripped — so the
    # comparison works without anybody being asked to fill in a field they do
    # not understand. It stays editable for the case the naming changes.
    series = models.SlugField(
        max_length=110,
        blank=True,
        db_index=True,
        help_text="Links this event to the same event in other years, for "
        "year-on-year comparison. Derived from the name; clear it to re-derive.",
    )
    ministry = models.ForeignKey(
        "org.Ministry",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="events",
        help_text="The ministry that owns this event. Empty for a national event "
        "the events team runs for the whole church.",
    )
    department = models.CharField(
        max_length=150,
        blank=True,
        help_text="Free-text organising department, from before ministries were a "
        "list. Kept so older events still show it; new events use the ministry.",
    )
    contact_name = models.CharField(max_length=150, blank=True)
    contact_phone = models.CharField(max_length=40, blank=True)
    contact_email = models.EmailField(max_length=254, blank=True)

    # --- the two switches, which are not the same question -----------------
    is_active = models.BooleanField(
        default=True,
        verbose_name="Active",
        help_text="Off archives the event: it stays in the records and reports "
        "but is no longer offered or managed.",
    )
    registration_open = models.BooleanField(
        default=False,
        help_text="The switch an administrator holds. Registration also has to "
        "be inside the window below, and the event under capacity.",
    )
    registration_opens_at = models.DateTimeField(null=True, blank=True)
    registration_closes_at = models.DateTimeField(null=True, blank=True)
    ignore_registration_window = models.BooleanField(
        default=False,
        verbose_name="Override the dates",
        help_text="Accept registrations even outside the window above. For an "
        "administrator taking a late registration deliberately.",
    )

    capacity = models.PositiveIntegerField(
        null=True, blank=True, help_text="Leave empty for no limit."
    )

    # --- money -------------------------------------------------------------
    payment_required = models.BooleanField(
        default=True,
        help_text="Off makes this a free event: no price is resolved, no gateway "
        "is invoked, and registration confirms immediately.",
    )
    currency = models.CharField(max_length=3, default="USD")

    # --- programme ---------------------------------------------------------
    programme_published = models.BooleanField(
        default=False,
        help_text="Show the programme on the public event page. Off while it "
        "is still being planned.",
    )

    # --- closing the books ---------------------------------------------------
    # Once the treasurer closes the books, nothing about the event's money or
    # registrations changes again (events/locks.py). Only the system
    # administrator can reopen them, with a reason that is audited.
    books_closed_at = models.DateTimeField(null=True, blank=True)
    books_closed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    books_close_note = models.CharField(max_length=300, blank=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="events_created",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-starts_on", "-created_at"]
        indexes = [models.Index(fields=["is_active", "registration_open"])]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        self.code = (self.code or "").strip().upper()
        if not self.slug:
            self.slug = slugify(self.name)[:110]
        if not self.series:
            self.series = series_of(self.name)
        super().save(*args, **kwargs)

    # --- derived state -----------------------------------------------------

    @property
    def confirmed_or_pending_count(self):
        return self.registrations.exclude(status="cancelled").count()

    @property
    def is_full(self):
        return self.capacity is not None and self.confirmed_or_pending_count >= self.capacity

    def registration_blocked_reason(self, when=None):
        """
        Why registration cannot be accepted right now, or "" when it can.

        Returning the reason rather than a boolean is deliberate: every caller
        needs to tell the member *why*, and reconstructing that from False is
        how the two drift apart.
        """
        if not self.is_active:
            return "This event is not currently open."
        if not self.registration_open:
            return "Registration for this event is closed."
        if self.is_full:
            return "This event is full."

        if self.ignore_registration_window:
            return ""

        now = when or timezone.now()
        if self.registration_opens_at and now < self.registration_opens_at:
            return f"Registration opens on {timezone.localtime(self.registration_opens_at):%d %B %Y}."
        if self.registration_closes_at and now > self.registration_closes_at:
            return "Registration for this event has closed."
        return ""

    @property
    def accepts_registrations(self):
        return self.registration_blocked_reason() == ""

    # --- pricing -----------------------------------------------------------

    def period_for(self, on_date=None):
        """The pricing period covering a date, or None."""
        on_date = on_date or timezone.localdate()
        return (
            self.pricing_periods.filter(starts_on__lte=on_date, ends_on__gte=on_date)
            .order_by("starts_on")
            .first()
        )

    def resolve_price(self, category, on_date=None):
        """
        What this category costs on this date, as (amount, period).

        `(0, None)` for a free event. Raises `PriceUnavailable` when the event
        charges but no price is configured for that category on that date —
        which must stop the registration rather than default to zero, because
        silently registering someone for nothing is a financial error nobody
        notices until reconciliation.
        """
        if not self.payment_required:
            return 0, None

        on_date = on_date or timezone.localdate()
        period = self.period_for(on_date)
        if period is None:
            raise PriceUnavailable(
                f"{self.name} has no pricing period covering {on_date:%d %B %Y}."
            )

        price = period.prices.filter(category=category).first()
        if price is None:
            raise PriceUnavailable(
                f"{self.name} has no {category} price for the {period.name} period."
            )
        return price.amount, period


class PriceUnavailable(Exception):
    """Raised when a paid event cannot price a category on a given date."""


class Review(models.Model):
    """
    What the team says about how the event went — the words that go into the
    close-out report beside the numbers.

    The variance notes explain the money: why the budget lines came out above
    or below the target, why spending differed from what was approved. The
    lessons and recommendations are for whoever runs the next one.
    """

    event = models.OneToOneField(Event, on_delete=models.CASCADE, related_name="review")
    projected_vs_target = models.TextField(blank=True)
    actual_vs_projected = models.TextField(blank=True)
    actual_vs_target = models.TextField(blank=True)
    income_note = models.TextField(blank=True)
    went_well = models.TextField(blank=True)
    lessons = models.TextField(blank=True)
    recommendations = models.TextField(blank=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    updated_at = models.DateTimeField(auto_now=True)

    MONEY_NOTES = ["projected_vs_target", "actual_vs_projected", "actual_vs_target", "income_note"]
    TEAM_NOTES = ["went_well", "lessons", "recommendations"]

    def __str__(self):
        return f"Review of {self.event}"


def series_of(name):
    """
    The recurring event behind a name: "NYC 2026" -> `nyc`.

    Only a *trailing* year is stripped. "Winter School 2025" and "Winter
    School 2026" are the same series; "Camp 2000 Choir" keeps its 2000,
    because there the year is part of the name rather than the edition.
    """
    stripped = YEAR_SUFFIX.sub("", (name or "").strip())
    return slugify(stripped or name or "")[:110]


class EventUserAssignment(models.Model):
    """
    Which organisers work on which event.

    The second half of "Access = Role Permission AND Event Assignment". It
    lives here rather than in `accounts` so the dependency runs one way:
    events know about users, users do not need to know about events.
    """

    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="assignments")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="event_assignments"
    )
    # What the person does on this event. Empty on assignments made before
    # roles were per event: those still work through the person's own roles,
    # exactly as they did, until somebody gives the assignment a role.
    role = models.ForeignKey(
        "accounts.Role",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="assignments",
        limit_choices_to={"kind": "event"},
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="event_assignments_made",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("event", "user")]
        ordering = ["event__name"]

    def __str__(self):
        return f"{self.user} on {self.event}"


class EventCategory(models.Model):
    """Adult, Youth, Child, Delegate, Minister — configured per event."""

    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="categories")
    name = models.CharField(max_length=80)
    description = models.CharField(max_length=200, blank=True)
    order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["order", "name"]
        unique_together = [("event", "name")]
        verbose_name_plural = "event categories"

    def __str__(self):
        return self.name


class PricingPeriod(models.Model):
    """Early / Normal / Late — a date range holding one price per category."""

    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="pricing_periods")
    name = models.CharField(max_length=80)
    starts_on = models.DateField()
    ends_on = models.DateField()
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["starts_on", "order"]
        unique_together = [("event", "name")]

    def __str__(self):
        return f"{self.name} ({self.starts_on:%d %b} - {self.ends_on:%d %b %Y})"

    @property
    def is_current(self):
        today = timezone.localdate()
        return self.starts_on <= today <= self.ends_on


class CategoryPrice(models.Model):
    period = models.ForeignKey(PricingPeriod, on_delete=models.CASCADE, related_name="prices")
    category = models.ForeignKey(
        EventCategory, on_delete=models.CASCADE, related_name="prices"
    )
    amount = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        ordering = ["category__order"]
        unique_together = [("period", "category")]

    def __str__(self):
        return f"{self.category} {self.period.name}: {self.amount}"


class CustomField(models.Model):
    """
    A question an administrator added to one event's registration form.

    Section 7 is explicit that "developers must never edit code to add a
    field", so the answer lives in `registrations.RegistrationFieldValue` and
    the question lives here.
    """

    class Kind(models.TextChoices):
        SHORT_TEXT = "short_text", "Short text"
        LONG_TEXT = "long_text", "Long text"
        NUMBER = "number", "Number"
        PHONE = "phone", "Phone number"
        EMAIL = "email", "Email address"
        DATE = "date", "Date"
        DROPDOWN = "dropdown", "Dropdown"
        RADIO = "radio", "Radio buttons"
        CHECKBOX = "checkbox", "Checkboxes (choose several)"
        YES_NO = "yes_no", "Yes / No"

    # The types whose answer must be one of the configured options.
    CHOICE_KINDS = {Kind.DROPDOWN, Kind.RADIO, Kind.CHECKBOX}

    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="custom_fields")
    key = models.SlugField(
        max_length=60,
        help_text="The name this answer is stored and exported under, e.g. "
        "tshirt-size. Changing it after registrations exist orphans their answers.",
    )
    label = models.CharField(max_length=150)
    help_text = models.CharField(max_length=300, blank=True)
    kind = models.CharField(max_length=20, choices=Kind, default=Kind.SHORT_TEXT)

    required = models.BooleanField(default=False)
    order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(
        default=True,
        help_text="Off retires the question from new forms without deleting the "
        "answers already collected.",
    )

    class Meta:
        ordering = ["order", "id"]
        unique_together = [("event", "key")]

    def __str__(self):
        return f"{self.label} ({self.event.code})"

    def save(self, *args, **kwargs):
        if not self.key:
            self.key = slugify(self.label)[:60]
        super().save(*args, **kwargs)

    @property
    def takes_options(self):
        return self.kind in self.CHOICE_KINDS

    @property
    def takes_many(self):
        return self.kind == self.Kind.CHECKBOX


class CustomFieldOption(models.Model):
    field = models.ForeignKey(CustomField, on_delete=models.CASCADE, related_name="options")
    value = models.CharField(max_length=100)
    label = models.CharField(max_length=150, blank=True)
    order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["order", "id"]
        unique_together = [("field", "value")]

    def __str__(self):
        return self.label or self.value

    def save(self, *args, **kwargs):
        if not self.label:
            self.label = self.value
        super().save(*args, **kwargs)
