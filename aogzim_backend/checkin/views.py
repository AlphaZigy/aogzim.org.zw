"""
The gate, attendance and badges.

Every endpoint is about one event and is held to the caller's region where
their role on the event is region-limited — the same limit as the
registration list, applied before anything else, so no parameter widens it.
"""

import datetime
import uuid

from django.db.models import Count
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from rest_framework import status
from rest_framework.response import Response

from accounts.access import region_limit
from accounts.api import EventPermission, method_permissions
from audit.record import record
from events.views import EventScopedView
from registrations.models import Registration

from .models import CheckIn
from .services import check_in, undo

# One upload from a phone that was offline for a morning. More than this and
# the request gets slow enough on a venue connection to time out and be
# retried, which is exactly the situation the client id exists for — but it
# is better not to provoke it.
MAX_SCANS_PER_UPLOAD = 200


def _scoped(request, event, queryset, field="region_id"):
    region = region_limit(request.user, event)
    return queryset.filter(**{field: region}) if region is not None else queryset


def gate_state(registration):
    """What the gate should do with this person, in one word."""
    if registration.status == Registration.Status.CANCELLED:
        return "cancelled"
    if registration.status != Registration.Status.CONFIRMED:
        return "unpaid"
    return "admit"


def person(registration):
    return {
        "reference": registration.reference,
        "name": registration.attendee.full_name,
        "category": registration.category.name if registration.category_id else "",
        "region": registration.region.name if registration.region_id else "",
        "assembly": registration.assembly.name if registration.assembly_id else "",
        "state": gate_state(registration),
        "amount": str(registration.amount) if registration.amount is not None else None,
        "currency": registration.currency,
    }


class Roster(EventScopedView):
    """
    Everybody the gate may meet, for checking offline.

    Compact on purpose — a convention of ten thousand is downloaded once per
    phone at the start of the day, over whatever signal the venue has. Each row
    is the reference, a name to compare with the face, and what to do.
    """

    permission_classes = [EventPermission]
    required_permission = "checkin.scan"

    def get(self, request, event_id):
        event = self.get_event()
        today = timezone.localdate()
        registrations = _scoped(
            request,
            event,
            Registration.objects.filter(event=event).select_related(
                "attendee", "category", "region", "assembly"
            ),
        ).order_by("attendee__full_name")

        inside = set(
            _scoped(
                request,
                event,
                CheckIn.objects.filter(event=event, day=today, undone_at__isnull=True),
                "registration__region_id",
            ).values_list("registration__reference", flat=True)
        )
        return Response(
            {
                "event": {"id": event.pk, "name": event.name, "code": event.code},
                "day": today.isoformat(),
                "generated_at": timezone.now(),
                "people": [person(r) for r in registrations],
                "checked_in": sorted(inside),
            }
        )


class Scans(EventScopedView):
    """
    One scan or a morning's worth: `{"scans": [{reference, client_id,
    scanned_at, method}]}`. Each is answered on its own — one bad reference
    does not refuse the rest of a phone's queue.
    """

    permission_classes = [EventPermission]
    required_permission = "checkin.scan"

    def post(self, request, event_id):
        event = self.get_event()
        scans = request.data.get("scans")
        if not isinstance(scans, list) or not scans:
            return Response(
                {"scans": "Send a list of scans."}, status=status.HTTP_400_BAD_REQUEST
            )
        if len(scans) > MAX_SCANS_PER_UPLOAD:
            return Response(
                {"scans": f"At most {MAX_SCANS_PER_UPLOAD} at a time."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        region = region_limit(request.user, event)
        results = []
        admitted = 0
        for scan in scans:
            scan = scan if isinstance(scan, dict) else {}
            try:
                client_id = uuid.UUID(str(scan.get("client_id")))
            except ValueError:
                client_id = None
            scanned_at = parse_datetime(str(scan.get("scanned_at") or "")) or None
            if scanned_at is not None and timezone.is_naive(scanned_at):
                scanned_at = timezone.make_aware(scanned_at)

            outcome = check_in(
                event=event,
                reference=str(scan.get("reference") or ""),
                user=request.user,
                client_id=client_id,
                scanned_at=scanned_at,
                method=str(scan.get("method") or "scan"),
                region=region,
            )
            if outcome.status == "admitted" and outcome.checkin and outcome.checkin.checked_in_by_id == request.user.pk:
                admitted += 1
            results.append(
                {
                    "client_id": str(client_id) if client_id else None,
                    "status": outcome.status,
                    "code": outcome.code,
                    "message": outcome.message,
                    "person": person(outcome.registration) if outcome.registration else None,
                    "checkin": outcome.checkin.pk if outcome.checkin else None,
                }
            )

        # One audit line per upload, not per person: a gate admitting two
        # thousand people would otherwise bury every other entry in the log.
        if admitted:
            record(
                "checkin.scan",
                f"{request.user.get_full_name()} checked in {admitted} "
                f"{'person' if admitted == 1 else 'people'} at {event.name}.",
                request=request,
                event=event,
            )
        return Response({"results": results})


class Undo(EventScopedView):
    permission_classes = [EventPermission]
    required_permission = "checkin.scan"

    def post(self, request, event_id, pk):
        event = self.get_event()
        checkin = get_object_or_404(
            _scoped(
                request,
                event,
                CheckIn.objects.select_related("registration__attendee"),
                "registration__region_id",
            ),
            pk=pk,
            event=event,
        )
        was_live = checkin.is_live
        undo(checkin, request.user)
        if was_live:
            record(
                "checkin.scan",
                f"{request.user.get_full_name()} undid the check-in of "
                f"{checkin.registration.attendee.full_name} ({checkin.registration.reference}) "
                f"on {checkin.day:%d %b}.",
                request=request,
                event=event,
                target=checkin.registration,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class Attendance(EventScopedView):
    """
    Who came, day by day. `?day=YYYY-MM-DD` picks the day the breakdown is
    for; without it, today if anyone came today, else the latest day anyone
    did.
    """

    permission_classes = [EventPermission]
    required_permission = "checkin.view"

    def get(self, request, event_id):
        event = self.get_event()
        live = _scoped(
            request,
            event,
            CheckIn.objects.filter(event=event, undone_at__isnull=True),
            "registration__region_id",
        )
        expected = _scoped(
            request,
            event,
            Registration.objects.filter(event=event, status=Registration.Status.CONFIRMED),
        ).count()

        days = [
            {"day": row["day"].isoformat(), "count": row["count"]}
            for row in live.values("day").annotate(count=Count("id")).order_by("day")
        ]

        day = parse_date(request.query_params.get("day") or "")
        if day is None:
            today = timezone.localdate()
            day = today if any(d["day"] == today.isoformat() for d in days) else (
                datetime.date.fromisoformat(days[-1]["day"]) if days else today
            )
        on_day = live.filter(day=day)

        def breakdown(field):
            return [
                {"label": row[field] or "Not given", "count": row["count"]}
                for row in on_day.values(field).annotate(count=Count("id")).order_by("-count")
            ]

        recent = on_day.select_related(
            "registration__attendee", "registration__category", "checked_in_by"
        )[:50]
        return Response(
            {
                "expected": expected,
                "attended_any_day": live.values("registration_id").distinct().count(),
                "days": days,
                "day": day.isoformat(),
                "on_day": on_day.count(),
                "by_category": breakdown("registration__category__name"),
                "by_region": breakdown("registration__region__name"),
                "recent": [
                    {
                        "id": c.pk,
                        "reference": c.registration.reference,
                        "name": c.registration.attendee.full_name,
                        "category": c.registration.category.name,
                        "scanned_at": c.scanned_at,
                        "by": c.checked_in_by.get_full_name() if c.checked_in_by else "",
                        "method": c.method,
                    }
                    for c in recent
                ],
            }
        )


class Badges(EventScopedView):
    """
    The confirmed registrations, shaped for printing badges.

    `registrations.view` rather than a permission of its own: a badge carries
    nothing the registration list does not already show this person.
    """

    permission_classes = [method_permissions(GET="registrations.view")]

    def get(self, request, event_id):
        event = self.get_event()
        registrations = _scoped(
            request,
            event,
            Registration.objects.filter(
                event=event, status=Registration.Status.CONFIRMED
            ).select_related("attendee", "category", "region", "assembly"),
        )
        if value := request.query_params.get("category"):
            registrations = registrations.filter(category_id=value)
        if value := request.query_params.get("region"):
            registrations = registrations.filter(region_id=value)
        registrations = registrations.order_by("region__name", "attendee__full_name")
        return Response(
            {
                "event": {"id": event.pk, "name": event.name, "code": event.code},
                "count": registrations.count(),
                # A print run, not a page: a sheet of badges is printed whole.
                # Capped so a mistaken "print everyone" at a national event
                # does not hand the browser forty thousand QR codes at once.
                "people": [person(r) for r in registrations[:2000]],
            }
        )
