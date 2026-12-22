"""
"What is mine to do?" — one answer per event, for the person asking.

The portal's home screen and each event's home page are built from this. The
people using them are not technical, so the screen does not offer sections to
explore; it says what is waiting for *them*: an organiser's unpaid people and
the cash they still hold, a treasurer's payments to check, a gate helper's
gate, an events team member's whole event.

Everything here goes through the same rules as the rest of the API —
`has_permission` for what may be done, `region_limit` for whose people — so a
number on the home screen is never one the person would be refused if they
clicked through to it.
"""

from collections import defaultdict
from decimal import Decimal

from django.db.models import Count, Q, Sum
from django.utils import timezone

from accounts.access import has_permission, region_limit
from common.documents import amount

# Each place in an event, the permission that opens it, in the order the event
# home shows them. The first ones are the day-to-day work.
SECTIONS = [
    ("registrations", "registrations.view"),
    ("payments", "payments.view"),
    ("checkin", "checkin.scan"),
    ("attendance", "checkin.view"),
    ("badges", "registrations.view"),
    ("books", "finance.view"),
    ("programme", "programme.view"),
    ("logistics", "logistics.view"),
    ("dashboard", "reports.view"),
    ("settings", "events.view"),
]


def _totals(rows, key="currency"):
    """{"USD": "120.00"} from rows of (currency, total)."""
    result = defaultdict(lambda: Decimal(0))
    for row in rows:
        result[row[key]] += row["total"] or 0
    return {currency: amount(total).replace(",", "") for currency, total in sorted(result.items())}


def role_on(user, event):
    """In words, what this person is on this event."""
    from events.models import EventUserAssignment

    assignment = (
        EventUserAssignment.objects.filter(event=event, user=user).select_related("role").first()
    )
    if assignment and assignment.role:
        return assignment.role.name
    names = [user_role.role.name for user_role in user.user_roles.select_related("role")]
    if names:
        return ", ".join(names)
    return "System administrator" if user.is_superuser else ""


def work_for(user, event):
    from checkin.models import CheckIn
    from finance.models import BudgetLine, Collection
    from payments.models import Payment
    from programme.models import Task
    from registrations.models import Registration

    def can(code):
        return has_permission(user, code, event)

    region = region_limit(user, event)
    data = {
        "id": event.pk,
        "name": event.name,
        "code": event.code,
        "venue": event.venue,
        "starts_on": event.starts_on,
        "ends_on": event.ends_on,
        "is_active": event.is_active,
        "registration_open": event.accepts_registrations,
        "closed_reason": event.registration_blocked_reason(),
        "payment_required": event.payment_required,
        "currency": event.currency,
        "role": role_on(user, event),
        "region": None,
        "sections": [name for name, code in SECTIONS if can(code)],
        "can": {
            "record_payment": can("payments.record_cash") and event.payment_required,
            "register": can("registrations.create"),
            "verify": can("payments.verify"),
            "open_close": can("events.manage_registration"),
            "team": can("events.update"),
            "close_books": can("finance.close"),
            "closeout": can("reports.financial"),
        },
        "books_closed": event.books_closed_at is not None,
        "has_ended": bool(
            (event.ends_on or event.starts_on) and (event.ends_on or event.starts_on) <= timezone.localdate()
        ),
    }
    if region is not None:
        from org.models import Region

        data["region"] = Region.objects.filter(pk=region).values_list("name", flat=True).first() or (
            "No region on your account"
        )

    if can("registrations.view"):
        people = Registration.objects.filter(event=event).exclude(
            status=Registration.Status.CANCELLED
        )
        if region is not None:
            people = people.filter(region_id=region)
        counts = people.aggregate(
            registered=Count("pk"),
            unpaid=Count(
                "pk",
                filter=Q(payment_status__in=[Registration.PaymentStatus.PENDING,
                                             Registration.PaymentStatus.FAILED]),
            ),
            confirmed=Count("pk", filter=Q(status=Registration.Status.CONFIRMED)),
        )
        data["people"] = {**counts, "capacity": event.capacity if region is None else None}
        if not event.payment_required:
            data["people"]["unpaid"] = 0

    if can("payments.view") and event.payment_required:
        payments = Payment.objects.filter(event=event)
        if region is not None:
            payments = payments.filter(
                pk__in=Payment.objects.filter(
                    event=event, items__registration__region_id=region
                ).values("pk")
            )
        paid = payments.filter(status=Payment.Status.PAID)
        data["money"] = {
            "received": _totals(paid.values("currency").annotate(total=Sum("amount"))),
            "ecocash_waiting": payments.filter(
                method=Payment.Method.ECOCASH, status=Payment.Status.PENDING
            ).count(),
            "cash_not_handed_in": paid.filter(
                method=Payment.Method.CASH, verified_at__isnull=True
            ).count(),
        }
        if can("payments.record_cash"):
            mine = paid.filter(
                method=Payment.Method.CASH, verified_at__isnull=True, recorded_by=user
            )
            data["money"]["cash_i_hold"] = {
                "count": mine.count(),
                "total": _totals(mine.values("currency").annotate(total=Sum("amount"))),
            }
            data["money"]["my_ecocash_waiting"] = payments.filter(
                method=Payment.Method.ECOCASH, status=Payment.Status.PENDING, recorded_by=user
            ).count()

    if can("finance.approve"):
        data["books"] = {
            "collections_to_verify": Collection.objects.live()
            .filter(event=event, verified_at__isnull=True)
            .exclude(recorded_by=user)
            .count(),
            "lines_to_decide": BudgetLine.objects.live()
            .filter(event=event, status=BudgetLine.Status.PROPOSED)
            .count(),
        }

    if can("checkin.view"):
        today = timezone.localdate()
        arrivals = CheckIn.objects.filter(event=event, undone_at__isnull=True)
        if region is not None:
            arrivals = arrivals.filter(registration__region_id=region)
        data["gate"] = {
            "today": arrivals.filter(day=today).values("registration").distinct().count(),
            "ever": arrivals.values("registration").distinct().count(),
            "running": bool(
                event.starts_on and event.starts_on <= today <= (event.ends_on or event.starts_on)
            ),
        }

    tasks = Task.objects.filter(event=event, assignee=user, done_at__isnull=True)
    data["my_tasks"] = {
        "open": tasks.count(),
        "overdue": tasks.filter(due_on__lt=timezone.localdate()).count(),
    }
    return data


def current_events(user, queryset):
    """
    The events worth showing on the home screen: active ones that have not
    finished more than a fortnight ago, soonest first, undated last.
    """
    from accounts.access import visible_events

    cutoff = timezone.localdate() - timezone.timedelta(days=14)
    events = visible_events(user, queryset).filter(is_active=True).filter(
        Q(ends_on__gte=cutoff) | Q(ends_on__isnull=True, starts_on__gte=cutoff)
        | Q(starts_on__isnull=True)
    )
    return sorted(events, key=lambda e: (e.starts_on is None, e.starts_on or timezone.localdate()))
