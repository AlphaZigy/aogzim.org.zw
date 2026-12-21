"""
The whole year at a glance — across every event, not one.

Three people open this screen and want different things from it.

**An event manager** wants to know what needs doing. Which event is filling,
which is not, which one is open for registration with no prices configured so
that every attempt to register is being refused right now. That is the
`attention` block, and it is the part of a dashboard that earns its place —
numbers are interesting, but a list of things that are wrong is useful.

**An accountant** wants the money: what is owed, what has come in, what is
outstanding and against which event. That is `finance`, and it is absent from
the response entirely for anyone without `reports.financial`.

**A church leader** wants to know whether the work is growing: how many people
across the year, from which regions, compared with last year.

All of it in one request, because a dashboard that fires eight requests over a
venue's connection paints in eight stages.
"""

import datetime
from collections import defaultdict

from django.db.models import Count, Q, Sum
from django.utils import timezone

from common.money import as_amount
from payments.models import Payment
from registrations.models import Registration

# How soon "closing soon" is. Two weeks is long enough to act on and short
# enough that the list does not fill with everything.
CLOSING_SOON_DAYS = 14

# The point at which an event's fill rate is worth mentioning either way.
FILLING_FAST = 0.85
BARELY_MOVING = 0.25


def _live(queryset):
    return queryset.exclude(status=Registration.Status.CANCELLED)


def _change(now, then):
    """
    The percentage change, or None when there is nothing to compare against.

    None rather than 0 or 100: "no comparison" and "no change" are different
    statements, and a dashboard that shows +100% because last year did not
    exist is lying with arithmetic.
    """
    if not then:
        return None
    return round((float(now) - float(then)) / float(then) * 100)


def _year_bounds(year):
    return datetime.date(year, 1, 1), datetime.date(year, 12, 31)


def registrations_in(events, year, *, to_date=None):
    """
    Live registrations for the events of a year.

    `to_date` cuts a comparison year off at the point this one has reached.
    Eight months of registrations against last year's twelve reports a fall
    that has not happened — the same trap as the money, and it has to be
    closed in both places.
    """
    start, end = _year_bounds(year)
    registrations = _live(
        Registration.objects.filter(event__in=events, event__starts_on__range=(start, end))
    )
    if to_date is not None:
        registrations = registrations.filter(created_at__date__lte=to_date)
    return registrations


def payments_in(events, year, *, to_date=None):
    """
    Settled payments for the events of a year.

    `to_date` cuts the previous year off at the same point this one has
    reached. Without it a part-finished year is compared against a complete
    one and the dashboard reports a collapse in income that has not happened.
    """
    start, end = _year_bounds(year)
    payments = Payment.objects.filter(
        event__in=events, event__starts_on__range=(start, end), status=Payment.Status.PAID
    )
    if to_date is not None:
        payments = payments.filter(paid_at__date__lte=to_date)
    return payments


def same_point_last_year(today, previous):
    """
    The same day of the previous year, as far as the calendar allows.

    29 February becomes 28 February rather than raising, which is the only
    date this has to be careful about.
    """
    try:
        return today.replace(year=previous)
    except ValueError:
        return today.replace(year=previous, day=28)


# ------------------------------------------------------------------ blocks --


def attention(events):
    """
    What is wrong, or about to be.

    Ordered by how much it matters, and each row says what to do rather than
    only what is true. The first two are the ones that quietly lose
    registrations: an event taking registrations it cannot price, and one that
    is full.
    """
    today = timezone.localdate()
    items = []

    for event in events:
        if not event.is_active:
            continue

        registered = event.confirmed_or_pending_count
        open_now = event.accepts_registrations

        # Registration is on, but nothing can actually be registered — either
        # there is no category to choose or no price for today. Every attempt
        # is being refused as we speak.
        if event.registration_open:
            if not event.categories.filter(is_active=True).exists():
                items.append(
                    {
                        "event": event.pk,
                        "name": event.name,
                        "level": "serious",
                        "title": "No categories",
                        "detail": (
                            "Registration is open but there is nothing to register as. "
                            "Every attempt is being refused."
                        ),
                        "action": "Add a category",
                    }
                )
            elif event.payment_required and event.period_for(today) is None:
                items.append(
                    {
                        "event": event.pk,
                        "name": event.name,
                        "level": "serious",
                        "title": "No price for today",
                        "detail": (
                            "Registration is open and the event charges, but no pricing "
                            "period covers today. Registrations are being refused."
                        ),
                        "action": "Add a pricing period",
                    }
                )

        if event.capacity:
            share = registered / event.capacity
            if share >= 1:
                items.append(
                    {
                        "event": event.pk,
                        "name": event.name,
                        "level": "serious",
                        "title": "Full",
                        "detail": f"{registered} of {event.capacity} places taken. Nobody else can register.",
                        "action": "Raise the capacity, or close registration",
                    }
                )
            elif share >= FILLING_FAST and open_now:
                items.append(
                    {
                        "event": event.pk,
                        "name": event.name,
                        "level": "warning",
                        "title": "Nearly full",
                        "detail": f"{event.capacity - registered} places left of {event.capacity}.",
                        "action": "Plan for the overflow",
                    }
                )

        # Closing soon, so anyone still meaning to register needs telling.
        if open_now and event.registration_closes_at:
            days = (timezone.localdate(event.registration_closes_at) - today).days
            if 0 <= days <= CLOSING_SOON_DAYS:
                items.append(
                    {
                        "event": event.pk,
                        "name": event.name,
                        "level": "warning",
                        "title": "Registration closes soon",
                        "detail": (
                            "Closes today."
                            if days == 0
                            else f"Closes in {days} day{'s' if days != 1 else ''}."
                        ),
                        # Every action has to be one the portal can carry out
                        # on the screen this row links to. "Send a reminder"
                        # is a real thing to do but not a thing in here, and
                        # an action that leads nowhere teaches people to stop
                        # reading the list.
                        "action": "Extend the date if more are expected",
                    }
                )

        # Coming up, but nobody can register — the commonest way an event is
        # quietly forgotten until a fortnight before it starts.
        if event.starts_on and not open_now and event.starts_on > today:
            days = (event.starts_on - today).days
            if days <= 60 and registered == 0:
                items.append(
                    {
                        "event": event.pk,
                        "name": event.name,
                        "level": "warning",
                        "title": "Starts soon, registration closed",
                        "detail": f"In {days} days, with nobody registered.",
                        "action": "Open registration",
                    }
                )
            elif open_now is False and event.registration_open is False and days <= 30:
                items.append(
                    {
                        "event": event.pk,
                        "name": event.name,
                        "level": "info",
                        "title": "Registration closed",
                        "detail": f"Starts in {days} days with {registered} registered.",
                        "action": "Reopen if more are expected",
                    }
                )

    order = {"serious": 0, "warning": 1, "info": 2}
    items.sort(key=lambda item: order.get(item["level"], 3))
    return items


def upcoming(events, limit=6):
    """The next few events, with how full each is."""
    today = timezone.localdate()
    rows = []

    for event in events:
        if not event.is_active or not event.starts_on or event.starts_on < today:
            continue
        registered = event.confirmed_or_pending_count
        rows.append(
            {
                "id": event.pk,
                "name": event.name,
                "code": event.code,
                "starts_on": event.starts_on.isoformat(),
                "days_to_go": (event.starts_on - today).days,
                "venue": event.venue,
                "registered": registered,
                "capacity": event.capacity,
                "share": round(registered / event.capacity, 3) if event.capacity else None,
                "open": event.accepts_registrations,
                "blocked_reason": event.registration_blocked_reason(),
            }
        )

    rows.sort(key=lambda row: row["days_to_go"])
    return rows[:limit]


def by_month(events, year, include_finance):
    """
    Registrations and money, month by month.

    Both years are returned separately rather than as one interleaved series,
    because two measures on one plot is two charts' worth of information
    pretending to be one.

    Money is omitted outright without `reports.financial`. Withholding the
    `finance` block while leaving twelve monthly totals in place would be a
    permission that only looks enforced.
    """
    start, end = _year_bounds(year)
    counted = defaultdict(int)
    for row in (
        _live(Registration.objects.filter(event__in=events, created_at__date__range=(start, end)))
        .values_list("created_at__month")
        .annotate(total=Count("id"))
    ):
        counted[row[0]] = row[1]

    collected = defaultdict(float)
    if include_finance:
        for row in (
            Payment.objects.filter(
                event__in=events, status=Payment.Status.PAID, paid_at__date__range=(start, end)
            )
            .values_list("paid_at__month")
            .annotate(total=Sum("amount"))
        ):
            collected[row[0]] = float(row[1] or 0)

    months = []
    for month in range(1, 13):
        row = {
            "month": month,
            "label": datetime.date(year, month, 1).strftime("%b"),
            "registrations": counted.get(month, 0),
        }
        if include_finance:
            row["collected"] = as_amount(collected.get(month, 0))
        months.append(row)
    return months


def regions(events, year, limit=8):
    """Where the year's people came from, across every event."""
    rows = list(
        registrations_in(events, year)
        .values("region__name")
        .annotate(count=Count("id"))
        .order_by("-count")
    )
    named = [row for row in rows if row["region__name"]]
    top = [{"label": row["region__name"], "count": row["count"]} for row in named[:limit]]

    tail = sum(row["count"] for row in named[limit:])
    if tail:
        # "4 more" on its own reads as a region called "4 more". Say what they
        # are, because this row sits in a list of place names.
        rest = len(named) - limit
        top.append(
            {"label": f"{rest} other region{'s' if rest != 1 else ''}", "count": tail}
        )
    unknown = sum(row["count"] for row in rows if not row["region__name"])
    if unknown:
        top.append({"label": "Not given", "count": unknown})
    return top


def per_event(events, year, previous, include_finance):
    """
    Every event in the year, beside the same event a year earlier.

    For an event that has already happened the comparison is final totals. For
    one still ahead it is *the same lead time* — how many had registered with
    the same number of days to go last year — because comparing a half-open
    event's total against a finished one says nothing.
    """
    today = timezone.localdate()
    start, end = _year_bounds(year)

    earlier = {
        event.series: event
        for event in events
        if event.starts_on and event.starts_on.year == previous and event.series
    }

    rows = []
    for event in sorted(
        (event for event in events if event.starts_on and start <= event.starts_on <= end),
        key=lambda event: event.starts_on,
    ):
        live = _live(event.registrations.all())
        registered = live.count()

        row = {
            "id": event.pk,
            "name": event.name,
            "series": event.series,
            "starts_on": event.starts_on.isoformat(),
            "registered": registered,
            "capacity": event.capacity,
            "past": event.starts_on < today,
        }

        last = earlier.get(event.series)
        if last:
            comparable = _live(last.registrations.all())
            if event.starts_on >= today:
                # Same distance out, so like for like.
                lead = (event.starts_on - today).days
                cutoff = last.starts_on - datetime.timedelta(days=lead)
                comparable = comparable.filter(created_at__date__lte=cutoff)

            row["previous"] = {
                "name": last.name,
                "registered": comparable.count(),
                "at_same_lead": event.starts_on >= today,
            }
            row["change"] = _change(registered, row["previous"]["registered"])

        if include_finance:
            row["expected"] = as_amount(live.aggregate(total=Sum("amount"))["total"])
            row["collected"] = as_amount(
                Payment.objects.filter(event=event, status=Payment.Status.PAID).aggregate(
                    total=Sum("amount")
                )["total"]
            )
            row["outstanding"] = as_amount(
                max(float(row["expected"]) - float(row["collected"]), 0)
            )

        rows.append(row)
    return rows


def finance(events, year, previous):
    """The money across the year, and how it compares with the same point last."""
    today = timezone.localdate()
    live = registrations_in(events, year)

    expected = live.aggregate(total=Sum("amount"))["total"] or 0
    collected = payments_in(events, year).aggregate(total=Sum("amount"))["total"] or 0

    # Cut last year off at today's date. Comparing eight months against twelve
    # would report a fall in income every year until December.
    cutoff = same_point_last_year(today, previous)
    before = (
        payments_in(events, previous, to_date=cutoff).aggregate(total=Sum("amount"))["total"] or 0
    )

    methods = [
        {
            "label": dict(Payment.Method.choices).get(row["method"], row["method"]),
            "amount": as_amount(row["total"]),
            "count": row["count"],
        }
        for row in payments_in(events, year)
        .values("method")
        .annotate(total=Sum("amount"), count=Count("id"))
        .order_by("-total")
    ]

    return {
        "expected": as_amount(expected),
        "collected": as_amount(collected),
        "outstanding": as_amount(max(float(expected) - float(collected), 0)),
        "collected_share": (
            round(float(collected) / float(expected) * 100) if expected else None
        ),
        "previous_collected": as_amount(before),
        "change": _change(collected, before),
        "compared_to": cutoff.isoformat(),
        "by_method": methods,
    }


def compile_for(events, *, year, include_finance):
    """Everything the overview draws, in one request."""
    events = list(events)
    previous = year - 1
    today = timezone.localdate()

    cutoff = same_point_last_year(today, previous)
    this_year = registrations_in(events, year)
    # Like for like: last year up to the same day.
    last_year = registrations_in(events, previous, to_date=cutoff)

    # Every event of the year, archived or not: a finished convention is
    # archived, and a dashboard that says "3 events" in a year with seven of
    # them is simply wrong.
    in_year = [event for event in events if event.starts_on and event.starts_on.year == year]

    report = {
        "year": year,
        "previous": previous,
        "currency": events[0].currency if events else "USD",
        "headline": {
            "registrations": {
                "now": this_year.count(),
                "then": last_year.count(),
                "change": _change(this_year.count(), last_year.count()),
            },
            # Households, not attendees. Across a year an attendee row belongs
            # to one registration, so counting them would simply repeat the
            # line above; the contact is what deduplicates — one phone number,
            # one family, however many events they came to.
            "households": {
                "now": this_year.values("contact_id").distinct().count(),
                "then": last_year.values("contact_id").distinct().count(),
                "change": _change(
                    this_year.values("contact_id").distinct().count(),
                    last_year.values("contact_id").distinct().count(),
                ),
            },
            "events": len(in_year),
            "upcoming": len([event for event in in_year if event.starts_on >= today]),
            "open_now": len([event for event in in_year if event.accepts_registrations]),
            "compared_to": cutoff.isoformat(),
        },
        "attention": attention(events),
        "upcoming_events": upcoming(events),
        "by_month": by_month(events, year, include_finance),
        "by_month_previous": by_month(events, previous, include_finance),
        "regions": regions(events, year),
        "events": per_event(events, year, previous, include_finance),
    }

    if include_finance:
        report["finance"] = finance(events, year, previous)
    return report
