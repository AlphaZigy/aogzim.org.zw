"""
Creating registrations.

One function, used by both doors: a member registering themselves on the
website, and an organiser entering someone at a desk. They differ in who is
recorded as the source and which checks may be overridden — not in what a
registration is — and writing it twice is how the two drift until only one of
them locks the price.

The whole thing is one transaction. A parent registering three children either
gets three registrations or none: two children registered and the third lost to
a dropped connection is worse than an error, because nobody can tell which
happened.
"""

from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from events.models import PriceUnavailable

from .fields import clean_answers
from .models import (
    Attendee,
    Contact,
    Registration,
    RegistrationFieldValue,
    possible_duplicates,
)


class RegistrationRefused(Exception):
    """
    The event cannot take this registration at all.

    Separate from a validation error because the answer is not "fix a field" —
    it is "registration is closed", "the event is full", or "this category has
    no price today". The caller turns it into a 409 with the reason.
    """

    def __init__(self, message, code="refused", extra=None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.extra = extra or {}


class DuplicateWarning(Exception):
    """
    Someone with this name and number is already registered.

    Section 8.4 asks for a warning, not a refusal: legitimate duplicates exist.
    The caller reports the matches, and a resubmission with
    `acknowledge_duplicates` goes through.
    """

    def __init__(self, matches):
        super().__init__("This attendee may already be registered for this event.")
        self.matches = matches


def find_or_create_contact(data):
    """
    The contact behind a phone number, created if new.

    Matching on the number rather than always creating is what makes a family
    one contact across three years of events — and it is why the number is
    normalised on the model rather than in a serializer.
    """
    from common.phone import try_normalise

    phone = try_normalise(data["phone"])
    contact, created = Contact.objects.get_or_create(
        phone=phone,
        defaults={"full_name": data["full_name"].strip(), "email": data.get("email", "")},
    )

    if not created:
        # Their name or email may have changed since last year. Take the new
        # one, but never blank a stored value with an empty field.
        fields = []
        name = data["full_name"].strip()
        if name and name != contact.full_name:
            contact.full_name = name
            fields.append("full_name")
        email = (data.get("email") or "").strip()
        if email and email.lower() != contact.email:
            contact.email = email
            fields.append("email")
        if fields:
            contact.save(update_fields=fields)

    return contact


@transaction.atomic
def register(
    *,
    event,
    contact_data,
    attendees_data,
    acknowledge_duplicates=False,
    source=Registration.Source.SELF,
    created_by=None,
    request=None,
    override_window=False,
):
    """
    Registers one or more attendees under one contact.

    Returns `(contact, [Registration, …])`. Raises `RegistrationRefused`,
    `DuplicateWarning`, or DRF's `ValidationError` for field problems.
    """
    if not attendees_data:
        raise serializers.ValidationError({"attendees": "Add at least one attendee."})

    _check_open(event, len(attendees_data), override_window)

    contact = find_or_create_contact(contact_data)
    today = timezone.localdate()

    # Duplicates are gathered across every attendee before anything is
    # written, so a family of three is warned about once rather than three
    # times in a row.
    if not acknowledge_duplicates:
        matches = _duplicates(event, contact, attendees_data)
        if matches:
            raise DuplicateWarning(matches)

    registrations = []
    for index, entry in enumerate(attendees_data):
        prefix = f"attendees.{index}."
        category = entry["category"]

        if category.event_id != event.pk:
            raise serializers.ValidationError(
                {f"{prefix}category": "That category is not on this event."}
            )
        if not category.is_active:
            raise serializers.ValidationError(
                {f"{prefix}category": f"{category.name} is not currently offered."}
            )

        answers = clean_answers(event, entry.get("answers"), prefix=prefix)

        try:
            amount, period = event.resolve_price(category, today)
        except PriceUnavailable as error:
            # A paid event with no price for this category today must stop.
            # Registering someone for nothing is a financial error nobody
            # notices until reconciliation.
            raise RegistrationRefused(str(error), code="no_price") from error

        attendee = Attendee.objects.create(
            contact=contact,
            full_name=entry["full_name"].strip(),
            gender=entry.get("gender", ""),
            date_of_birth=entry.get("date_of_birth"),
            phone=entry.get("phone", ""),
            email=entry.get("email", ""),
            region=entry.get("region"),
            assembly=entry.get("assembly"),
            is_contact_person=entry.get("is_contact_person", False),
        )

        registration = Registration(
            event=event,
            attendee=attendee,
            contact=contact,
            category=category,
            # Snapshotted, so a transfer next year does not rewrite this
            # year's regional report.
            region=entry.get("region"),
            assembly=entry.get("assembly"),
            amount=amount,
            currency=event.currency,
            pricing_period=period,
            priced_on=today,
            source=source,
            created_by=created_by,
        )

        if not event.payment_required:
            # Section 5.4: no gateway is invoked, and the flow is simply
            # register then confirm.
            registration.payment_status = Registration.PaymentStatus.NOT_REQUIRED
            registration.status = Registration.Status.CONFIRMED
            registration.confirmed_at = timezone.now()

        if request is not None:
            registration.submitted_ip = _client_ip(request)
            registration.user_agent = request.META.get("HTTP_USER_AGENT", "")[:300]

        registration.save()

        RegistrationFieldValue.objects.bulk_create(
            [
                RegistrationFieldValue(
                    registration=registration,
                    field=answer["field"],
                    field_key=answer["field_key"],
                    field_label=answer["field_label"],
                    value=answer["value"],
                )
                for answer in answers
            ]
        )
        registrations.append(registration)

    return contact, registrations


# ------------------------------------------------------------------ checks --


def _check_open(event, wanted, override_window):
    """
    Whether the event can take this many more people, right now.

    Capacity is checked before the general "why is registration blocked?"
    reason, and against the number actually being registered. A family of
    three arriving at an event with two places left is a different problem
    from a closed event, and telling them "this event is full" when two places
    remain sends them away for no reason.
    """
    if event.capacity is not None:
        remaining = event.capacity - event.confirmed_or_pending_count
        if wanted > remaining:
            raise RegistrationRefused(
                f"Only {remaining} place(s) left, and you are registering {wanted}."
                if remaining > 0
                else "This event is full.",
                code="capacity",
                extra={"remaining": max(remaining, 0)},
            )

    reason = event.registration_blocked_reason()

    # An organiser with the permission may take a late registration — section
    # 5.3. They may not resurrect an archived event, and the capacity check
    # above has already run, because a venue's limit is a fire-safety number
    # rather than a policy.
    if reason and override_window and event.is_active and event.registration_open:
        reason = ""

    if reason:
        raise RegistrationRefused(reason, code="closed")


def _duplicates(event, contact, attendees_data):
    """Existing registrations that look like the ones being submitted."""
    found = []
    for entry in attendees_data:
        number = entry.get("phone") or contact.phone
        for match in possible_duplicates(event, entry["full_name"], number):
            found.append(
                {
                    "name": match.attendee.full_name,
                    "reference": match.reference,
                    "category": match.category.name,
                    "registered_on": match.created_at.date().isoformat(),
                }
            )
    return found


def _client_ip(request):
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR") or None
