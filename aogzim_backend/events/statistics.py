"""
The numbers an organiser plans an event from.

Section 10 asks for three separable things, and they are separated here
because the specification is explicit that they must be: counts, **logistics**
(how many beds, how many shirts, how many meals), and **money**.

Money is the one that matters for access. Section 10.1 and the worked question
in 16.1 — "what happens when an organiser may register but not see finances?"
— mean the financial block is not merely hidden in React. It is computed only
when the caller holds `reports.financial`, and absent from the response
otherwise, so a curious look at the network tab shows nothing either.

Everything returns shapes the charts can draw directly. A frontend that has to
pivot and total before it can render is a frontend where two screens quietly
disagree about the same number.
"""

import datetime

from django.db.models import Count, Q, Sum
from django.utils import timezone

from common.money import as_amount
from payments.models import Payment
from registrations.models import Registration, RegistrationFieldValue


def _all(event, region=None):
    """
    Every registration for the event — or, for an organiser confined to one
    region, every registration from that region.

    The one place the region limit is applied. Each figure on the dashboard
    starts here, so a regional dashboard cannot have one chart that quietly
    shows the national number.
    """
    registrations = Registration.objects.filter(event=event)
    if region is not None:
        registrations = registrations.filter(region_id=region)
    return registrations


def _live(event, region=None):
    """Registrations that count: everything except the cancelled ones."""
    return _all(event, region).exclude(status=Registration.Status.CANCELLED)


def headline(event, region=None):
    """
    The handful of numbers a dashboard leads with.

    Stat tiles, not a chart — a single current value is not a one-bar bar
    chart.
    """
    live = _live(event, region)
    total = live.count()
    confirmed = live.filter(status=Registration.Status.CONFIRMED).count()

    days_to_go = None
    if event.starts_on:
        days_to_go = (event.starts_on - timezone.localdate()).days

    return {
        "registered": total,
        "confirmed": confirmed,
        "pending": total - confirmed,
        "attendees": live.values("attendee_id").distinct().count(),
        "households": live.values("contact_id").distinct().count(),
        "cancelled": _all(event, region)
        .filter(status=Registration.Status.CANCELLED)
        .count(),
        # Capacity is national. One region's count against it is a percentage
        # of nothing in particular, so a regional dashboard does not get one.
        "capacity": event.capacity if region is None else None,
        "capacity_used": (
            round(total / event.capacity * 100)
            if event.capacity and region is None
            else None
        ),
        "days_to_go": days_to_go,
    }


def over_time(event, days=30, region=None):
    """
    Registrations per day, and the running total.

    A line, not bars: the job is trend over time. The running total is the
    series that answers "are we going to fill it", which is the question an
    organiser actually has.
    """
    live = _live(event, region)
    today = timezone.localdate()
    start = today - datetime.timedelta(days=days - 1)

    counted = dict(
        live.filter(created_at__date__gte=start)
        .values_list("created_at__date")
        .annotate(total=Count("id"))
    )
    # Everything before the window still counts towards the running total, or
    # the line would start at zero on an event that has been open for months.
    running = live.filter(created_at__date__lt=start).count()

    series = []
    for offset in range(days):
        day = start + datetime.timedelta(days=offset)
        added = counted.get(day, 0)
        running += added
        series.append({"date": day.isoformat(), "added": added, "total": running})
    return series


def by_category(event, region=None):
    """
    How many in each category.

    Nominal categories, so the chart draws them in one colour — a
    darker-where-bigger ramp would double-encode the bar length as hue and
    tell the reader nothing the bar has not already said.
    """
    rows = (
        _live(event, region)
        .values("category__name")
        .annotate(count=Count("id"))
        .order_by("-count", "category__name")
    )
    return [{"label": row["category__name"], "count": row["count"]} for row in rows]


def by_region(event, region=None):
    """Where people are coming from — section 10.4's regional analytics."""
    rows = (
        _live(event, region)
        .values("region__name")
        .annotate(count=Count("id"))
        .order_by("-count")
    )
    return [
        {"label": row["region__name"] or "Not given", "count": row["count"]}
        for row in rows
    ]


def by_assembly(event, limit=10, region=None):
    """
    The assemblies sending the most people.

    Capped, and the tail folded into one row rather than drawn as a
    hundred-bar chart nobody can read. Section 10.4 wants the pattern, not the
    census.
    """
    rows = list(
        _live(event, region)
        .values("assembly__name")
        .annotate(count=Count("id"))
        .order_by("-count")
    )
    named = [row for row in rows if row["assembly__name"]]
    unnamed = sum(row["count"] for row in rows if not row["assembly__name"])

    top = [{"label": row["assembly__name"], "count": row["count"]} for row in named[:limit]]
    tail = sum(row["count"] for row in named[limit:])
    if tail:
        top.append({"label": f"{len(named) - limit} other assemblies", "count": tail})
    if unnamed:
        top.append({"label": "Not given", "count": unnamed})
    return top


def statuses(event, region=None):
    """
    The two independent statuses, side by side.

    Status colours, so every segment carries its own label — colour alone is
    never the identity channel for a state.
    """
    live = _all(event, region)
    registration = live.values("status").annotate(count=Count("id"))
    payment = _live(event, region).values("payment_status").annotate(count=Count("id"))

    labels = dict(Registration.Status.choices)
    payment_labels = dict(Registration.PaymentStatus.choices)

    return {
        "registration": [
            {"key": row["status"], "label": labels.get(row["status"], row["status"]), "count": row["count"]}
            for row in registration
        ],
        "payment": [
            {
                "key": row["payment_status"],
                "label": payment_labels.get(row["payment_status"], row["payment_status"]),
                "count": row["count"],
            }
            for row in payment
        ],
    }


def logistics(event, region=None):
    """
    Section 10.3 — how many shirts, how many beds, how many meals.

    Built from the answers to whatever the administrator asked, because that
    is the only place the information exists. A question with more than
    twenty distinct answers is free text rather than a choice, and counting it
    would produce a chart of one-tall bars, so it is left out.
    """
    answers = RegistrationFieldValue.objects.filter(
        registration__event=event
    ).exclude(registration__status=Registration.Status.CANCELLED)
    if region is not None:
        answers = answers.filter(registration__region_id=region)

    fields = {}
    for field in event.custom_fields.filter(is_active=True).order_by("order", "id"):
        if not field.takes_options and field.kind != field.Kind.YES_NO:
            continue

        counted = (
            answers.filter(field_key=field.key)
            .values("value")
            .annotate(count=Count("id"))
            .order_by("-count")
        )
        rows = [{"label": row["value"], "count": row["count"]} for row in counted]
        if not rows or len(rows) > 20:
            continue

        # An option list has an order the administrator chose — sizes run
        # S, M, L, XL, not commonest-first — and a chart that reorders them
        # by count is harder to read, not easier.
        if field.takes_options:
            order = list(field.options.values_list("value", flat=True))
            rows.sort(key=lambda row: order.index(row["label"]) if row["label"] in order else 99)

        fields[field.key] = {
            "label": field.label,
            "ordered": field.takes_options,
            "answered": sum(row["count"] for row in rows),
            "rows": rows,
        }
    return fields


def finance(event):
    """
    The money. Only ever computed for a caller holding `reports.financial`.

    "Expected" is the sum of the locked prices on live registrations — what
    the event is owed. "Collected" is what has actually settled. The gap is
    the number a treasurer is looking for.
    """
    live = _live(event)

    expected = live.aggregate(total=Sum("amount"))["total"] or 0
    collected = (
        Payment.objects.filter(event=event, status=Payment.Status.PAID).aggregate(
            total=Sum("amount")
        )["total"]
        or 0
    )
    refunded = (
        Payment.objects.filter(event=event, status=Payment.Status.REFUNDED).aggregate(
            total=Sum("amount")
        )["total"]
        or 0
    )

    by_method = [
        {
            "label": dict(Payment.Method.choices).get(row["method"], row["method"]),
            "amount": as_amount(row["total"]),
            "count": row["count"],
        }
        for row in Payment.objects.filter(event=event, status=Payment.Status.PAID)
        .values("method")
        .annotate(total=Sum("amount"), count=Count("id"))
        .order_by("-total")
    ]

    per_category = [
        {
            "label": row["category__name"],
            "expected": as_amount(row["expected"]),
            "collected": as_amount(row["collected"]),
        }
        for row in live.values("category__name")
        .annotate(
            expected=Sum("amount"),
            collected=Sum(
                "amount", filter=Q(payment_status=Registration.PaymentStatus.PAID)
            ),
        )
        .order_by("-expected")
    ]

    return {
        "currency": event.currency,
        "expected": as_amount(expected),
        "collected": as_amount(collected),
        "outstanding": as_amount(max(expected - collected, 0)),
        "refunded": as_amount(refunded),
        "collected_share": (
            round(float(collected) / float(expected) * 100) if expected else None
        ),
        "by_method": by_method,
        "by_category": per_category,
    }


def compile_for(event, *, include_finance, days=30, region=None):
    """
    Everything the dashboard draws, in one request.

    `region` confines every figure to one region's registrations, for a
    Ministry Organiser. Money is never part of a regional dashboard: payments
    are recorded per household, not per region, so a regional total would be
    a number that reconciles with nothing.
    """
    report = {
        "event": {
            "id": event.pk,
            "name": event.name,
            "code": event.code,
            "starts_on": event.starts_on.isoformat() if event.starts_on else None,
            "currency": event.currency,
            "payment_required": event.payment_required,
        },
        "region": region,
        "headline": headline(event, region=region),
        "over_time": over_time(event, days=days, region=region),
        "by_category": by_category(event, region=region),
        "by_region": by_region(event, region=region),
        "by_assembly": by_assembly(event, region=region),
        "statuses": statuses(event, region=region),
        "logistics": logistics(event, region=region),
    }
    # Absent, not empty and not zeroed: a caller without the permission should
    # find nothing in the response to read, not a shape with the values
    # blanked out.
    if include_finance and region is None:
        report["finance"] = finance(event)
    return report
