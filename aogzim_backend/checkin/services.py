"""
Deciding at the gate.

One function, `check_in`, used by both the live scan and the offline upload,
so a person is admitted by the same rules whether the phone had signal or not.

The rules, in the order they are checked:

* the reference must exist and belong to this event — otherwise "not found",
  the same answer for both, so a scan of another event's badge says nothing
  about that event;
* a region-limited scanner may only admit their own region's people;
* a cancelled registration is refused;
* a registration that is not yet confirmed — in practice, not paid — is
  refused with `unpaid`, so the gate can send them to pay first;
* somebody already in today is not counted again: the answer is "already in",
  with when and by whom, which is what the person at the gate needs to know.
"""

import datetime
import uuid
from dataclasses import dataclass, field

from django.db import IntegrityError, transaction
from django.utils import timezone

from registrations.models import Registration

from .models import CheckIn

# How far an offline scan's own clock is believed. A phone queued overnight is
# normal; one claiming last month, or next week, has a wrong clock, and the
# moment the server heard of it is the better guess.
TRUSTED_PAST = datetime.timedelta(days=7)
TRUSTED_FUTURE = datetime.timedelta(minutes=5)


@dataclass
class Outcome:
    """What the gate is told. `status` is admitted, already or refused."""

    status: str
    code: str = ""
    message: str = ""
    registration: Registration | None = None
    checkin: CheckIn | None = None
    extra: dict = field(default_factory=dict)


def trusted_time(claimed):
    now = timezone.now()
    if claimed is None:
        return now
    if claimed > now + TRUSTED_FUTURE or claimed < now - TRUSTED_PAST:
        return now
    return claimed


def check_in(*, event, reference, user, client_id=None, scanned_at=None, method="scan", region=None):
    """
    Admits one person, or says why not. Safe to call twice with the same
    `client_id`: the second call reports what the first one did.
    """
    client_id = client_id or uuid.uuid4()

    earlier = (
        CheckIn.objects.select_related("registration__attendee", "checked_in_by")
        .filter(client_id=client_id)
        .first()
    )
    if earlier is not None:
        return Outcome(
            status="admitted",
            registration=earlier.registration,
            checkin=earlier,
            message=f"{earlier.registration.attendee.full_name} is checked in.",
        )

    reference = (reference or "").strip().upper()
    when = trusted_time(scanned_at)
    day = timezone.localdate(when)

    with transaction.atomic():
        registration = (
            Registration.objects.select_for_update()
            .select_related("attendee", "category", "region")
            .filter(event=event, reference=reference)
            .first()
        )
        if registration is None or (region is not None and registration.region_id != region):
            return Outcome(
                status="refused",
                code="not_found",
                message="No registration with that reference for this event.",
            )

        name = registration.attendee.full_name
        if registration.status == Registration.Status.CANCELLED:
            return Outcome(
                status="refused",
                code="cancelled",
                registration=registration,
                message=f"{name}'s registration was cancelled.",
            )
        if registration.status != Registration.Status.CONFIRMED:
            return Outcome(
                status="refused",
                code="unpaid",
                registration=registration,
                message=f"{name} has not paid yet — {registration.currency} {registration.amount} is due.",
            )

        already = (
            CheckIn.objects.select_related("checked_in_by")
            .filter(registration=registration, day=day, undone_at__isnull=True)
            .first()
        )
        if already is not None:
            by = already.checked_in_by.get_full_name() if already.checked_in_by else "the gate"
            at = timezone.localtime(already.scanned_at).strftime("%H:%M")
            return Outcome(
                status="already",
                code="already",
                registration=registration,
                checkin=already,
                message=f"{name} is already in — checked in at {at} by {by}.",
            )

        try:
            with transaction.atomic():
                checkin = CheckIn.objects.create(
                    event=event,
                    registration=registration,
                    day=day,
                    scanned_at=when,
                    checked_in_by=user,
                    method=method if method in CheckIn.Method.values else CheckIn.Method.SCAN,
                    client_id=client_id,
                )
        except IntegrityError:
            # The same upload arrived twice at once and the other copy won.
            # Report what it did rather than an error for a scan that worked.
            checkin = CheckIn.objects.get(client_id=client_id)

    return Outcome(
        status="admitted",
        registration=registration,
        checkin=checkin,
        message=f"{name} is checked in.",
    )


def undo(checkin, user):
    """Takes back a mistaken check-in. The row stays, marked, for the record."""
    if checkin.undone_at is None:
        checkin.undone_at = timezone.now()
        checkin.undone_by = user
        checkin.save(update_fields=["undone_at", "undone_by"])
    return checkin
