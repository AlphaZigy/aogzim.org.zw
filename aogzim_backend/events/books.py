"""
Closing an event's books, and — rarely — reopening them.

Closing is the treasurer's last act on an event. It is refused while anything
is still undecided, because a closed account with a payment nobody checked is
not closed, only hidden:

  - the event has not finished;
  - an EcoCash or online payment is still waiting;
  - cash an organiser took has not been handed in;
  - a service collection has not been verified by a second person;
  - a budget line is still waiting for a decision.

Spending approved but not yet paid does not block it — some invoices arrive
late — but it is listed, so closing over it is a decision rather than an
oversight.

Reopening belongs to the system administrator only, needs a reason, and is
audited like everything else. It should be needed for a mistake, not a habit.
"""

from django.db import transaction
from django.utils import timezone

from audit.record import record


class BooksRefused(Exception):
    def __init__(self, message, code="refused"):
        self.message = message
        self.code = code
        super().__init__(message)


def readiness(event):
    """What still stands in the way of closing, and what to know before closing."""
    from finance.models import BudgetLine, Collection, Payout
    from payments.models import Payment

    blocking, warnings = [], []
    today = timezone.localdate()
    last_day = event.ends_on or event.starts_on
    if last_day is None:
        blocking.append("The event has no dates.")
    elif today < last_day:
        blocking.append(f"The event has not finished: its last day is {last_day:%d %B %Y}.")

    payments = Payment.objects.filter(event=event)
    waiting = payments.filter(status=Payment.Status.PENDING).count()
    if waiting:
        blocking.append(f"{waiting} payment(s) still waiting — EcoCash to find on the statement, or online.")
    cash = payments.filter(
        method=Payment.Method.CASH, status=Payment.Status.PAID, verified_at__isnull=True
    ).count()
    if cash:
        blocking.append(f"{cash} cash payment(s) not yet handed in to the treasurer.")
    collections = Collection.objects.live().filter(event=event, verified_at__isnull=True).count()
    if collections:
        blocking.append(f"{collections} collection(s) not yet verified.")
    lines = BudgetLine.objects.live().filter(event=event, status=BudgetLine.Status.PROPOSED).count()
    if lines:
        blocking.append(f"{lines} budget line(s) waiting for a decision.")

    for line in BudgetLine.objects.live().filter(event=event, status=BudgetLine.Status.APPROVED):
        paid = sum(p.amount for p in Payout.objects.live().filter(line=line))
        if paid < line.amount:
            warnings.append(
                f"“{line.description}”: {line.tender} {line.amount - paid:,.2f} approved but not paid."
            )
    return {"blocking": blocking, "warnings": warnings}


def state(event):
    closed = event.books_closed_at is not None
    data = {
        "closed": closed,
        "closed_at": event.books_closed_at.isoformat() if closed else None,
        "closed_by": event.books_closed_by.get_full_name() if event.books_closed_by_id else "",
        "note": event.books_close_note,
    }
    if not closed:
        data.update(readiness(event))
    return data


def close(event, user, note, request=None):
    from .models import Event

    with transaction.atomic():
        event = Event.objects.select_for_update().get(pk=event.pk)
        if event.books_closed_at:
            raise BooksRefused("The books are already closed.", "already_closed")
        check = readiness(event)
        if check["blocking"]:
            raise BooksRefused(" ".join(check["blocking"]), "not_ready")
        event.books_closed_at = timezone.now()
        event.books_closed_by = user
        event.books_close_note = note
        event.save(update_fields=["books_closed_at", "books_closed_by", "books_close_note", "updated_at"])
        record(
            "finance.books.close",
            f"{user.get_full_name()} closed the books of {event.name}."
            + (f" Note: {note}" if note else "")
            + (f" Approved and unpaid: {'; '.join(check['warnings'])}" if check["warnings"] else ""),
            actor=user,
            request=request,
            event=event,
        )
    return event


def reopen(event, user, reason, request=None):
    from .models import Event

    if not user.is_superuser:
        raise BooksRefused("Only the system administrator can reopen closed books.", "forbidden")
    if not reason.strip():
        raise BooksRefused("Say why the books are being reopened.", "reason")
    with transaction.atomic():
        event = Event.objects.select_for_update().get(pk=event.pk)
        if not event.books_closed_at:
            raise BooksRefused("The books are not closed.", "not_closed")
        closed = f"closed {timezone.localtime(event.books_closed_at):%d %B %Y}"
        event.books_closed_at = None
        event.books_closed_by = None
        event.books_close_note = ""
        event.save(update_fields=["books_closed_at", "books_closed_by", "books_close_note", "updated_at"])
        record(
            "finance.books.reopen",
            f"{user.get_full_name()} reopened the books of {event.name} ({closed}). Reason: {reason}",
            actor=user,
            request=request,
            event=event,
        )
    return event
