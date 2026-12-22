"""
The treasurer's report, and the payments list as a spreadsheet.

The report is what gets printed, signed and filed: what was received, in each
currency, never converted; who took it; who checked it; what is still waiting
to be checked; and the receipt for every payment. Its reference ties it to the
audit entry written when it was produced.
"""

from collections import defaultdict
from decimal import Decimal

from django.db.models import Prefetch
from django.utils import timezone

from common import documents
from common.documents import amount, local

from .models import Payment, PaymentItem

RECEIVED = {Payment.Status.PAID, Payment.Status.REFUNDED}


def payments_for(event, region=None):
    payments = (
        Payment.objects.filter(event=event)
        .select_related("contact", "recorded_by", "verified_by", "receiving_number")
        .prefetch_related(
            Prefetch(
                "items",
                queryset=PaymentItem.objects.select_related(
                    "registration__attendee", "registration__category"
                ),
            )
        )
    )
    if region is not None:
        payments = payments.filter(items__registration__region_id=region).distinct()
    return payments


def _name(user):
    return (user.get_full_name() if user else "") or "—"


def _captured(payment):
    """Who took it: the organiser, or nobody because the member paid online."""
    if payment.recorded_by:
        return _name(payment.recorded_by)
    if payment.method == Payment.Method.ONLINE:
        return "Online (member paid)"
    return "Not recorded"


def _method(payment):
    if payment.method == Payment.Method.ECOCASH and payment.ecocash_txn:
        return f"EcoCash {payment.ecocash_txn}"
    return payment.get_method_display()


# ---------------------------------------------------------------- the report --


def treasurer_report(event, *, entry, user, reference, region=None):
    payments = list(payments_for(event, region).order_by("paid_at", "created_at"))

    received = [p for p in payments if p.status in RECEIVED and p.method != Payment.Method.WAIVED]
    waiting_ecocash = [
        p for p in payments
        if p.method == Payment.Method.ECOCASH and p.status == Payment.Status.PENDING
    ]
    rejected = [
        p for p in payments
        if p.method == Payment.Method.ECOCASH and p.status == Payment.Status.FAILED
    ]
    cash_held = [
        p for p in received
        if p.method == Payment.Method.CASH and p.status == Payment.Status.PAID
        and p.verified_at is None
    ]

    # Per currency, never converted.
    zero = Decimal("0")
    by_currency = defaultdict(lambda: defaultdict(lambda: zero))
    for p in received:
        row = by_currency[p.currency]
        if p.status == Payment.Status.REFUNDED:
            row["refunded"] += p.amount
            continue
        row[p.method] += p.amount
        row["total"] += p.amount
        if p.method == Payment.Method.CASH and p.verified_at is None:
            row["held"] += p.amount
    for p in waiting_ecocash:
        by_currency[p.currency]["waiting"] += p.amount

    # Per person who took the money.
    people = defaultdict(lambda: defaultdict(lambda: zero))
    for p in received:
        if p.status != Payment.Status.PAID:
            continue
        row = people[(_captured(p), p.currency)]
        row["count"] += 1
        row[p.method] += p.amount
        if p.method == Payment.Method.CASH:
            row["cash_in" if p.verified_at else "cash_held"] += p.amount
    for p in waiting_ecocash:
        row = people[(_captured(p), p.currency)]
        row["ecocash_waiting"] += p.amount

    numbers = defaultdict(lambda: {"count": 0, "total": defaultdict(lambda: zero)})
    for p in received:
        if p.method == Payment.Method.ECOCASH and p.status == Payment.Status.PAID:
            key = (p.paid_to, p.receiving_number.account_name if p.receiving_number else "")
            numbers[key]["count"] += 1
            numbers[key]["total"][p.currency] += p.amount

    from finance.services import summary as books_summary

    books = None if region is not None else books_summary(event)

    def build(kit):
        story = [
            kit.p("Treasurer's report — registration fees", kit.title),
            kit.p(
                f"{event.name}"
                + (f"  ·  {documents.event_dates(event)}" if event.starts_on else "")
                + (f"  ·  {event.venue}" if event.venue else ""),
                kit.small,
            ),
            kit.p(f"Position as at {local(timezone.now())}. Amounts are in the currency "
                  "they were paid in and are never converted.", kit.small),
            kit.space(8),
            kit.p("Received, by currency", kit.heading),
        ]
        rows = []
        for currency in sorted(by_currency):
            r = by_currency[currency]
            rows.append([
                currency,
                amount(r[Payment.Method.CASH]),
                amount(r[Payment.Method.ECOCASH]),
                amount(r[Payment.Method.ONLINE] + r[Payment.Method.BANK]),
                kit.raw(f"<b>{amount(r['total'])}</b>", kit.cell_right),
                amount(r["held"]),
                amount(r["waiting"]),
                amount(r["refunded"]),
            ])
        if rows:
            story.append(kit.table(
                ["Currency", "Cash", "EcoCash", "Online", "Total received",
                 "Cash not yet handed in", "EcoCash to check", "Refunded"],
                rows, [0.1, 0.12, 0.12, 0.11, 0.14, 0.15, 0.14, 0.12],
                numeric={1, 2, 3, 4, 5, 6, 7},
            ))
            story.append(kit.space(3))
            story.append(kit.p(
                "Total received counts cash when the organiser takes it and EcoCash only once "
                "a treasurer has found it on the statement. \"Cash not yet handed in\" is part "
                "of the total, still held by the organiser named below. \"EcoCash to check\" "
                "is not counted until it is verified.", kit.small))
        else:
            story.append(kit.p("No money has been received for this event yet."))

        story.append(kit.p("Who took the money", kit.heading))
        rows = []
        for (who, currency), r in sorted(people.items()):
            rows.append([
                who, currency, str(int(r["count"])),
                amount(r["cash_in"]), amount(r["cash_held"]),
                amount(r[Payment.Method.ECOCASH]), amount(r["ecocash_waiting"]),
                amount(r[Payment.Method.ONLINE] + r[Payment.Method.BANK]),
            ])
        if rows:
            story.append(kit.table(
                ["Captured by", "Cur.", "Count", "Cash handed in", "Cash still held",
                 "EcoCash verified", "EcoCash to check", "Online"],
                rows, [0.22, 0.07, 0.09, 0.12, 0.12, 0.13, 0.13, 0.12],
                numeric={2, 3, 4, 5, 6, 7},
            ))
        else:
            story.append(kit.p("Nobody has recorded a payment yet."))

        if numbers:
            story.append(kit.p("EcoCash numbers paid into", kit.heading))
            story.append(kit.table(
                ["Number", "Account name", "Payments", "Verified total"],
                [[number, name, str(data["count"]),
                  ", ".join(f"{c} {amount(v)}" for c, v in sorted(data["total"].items()))]
                 for (number, name), data in sorted(numbers.items())],
                [0.22, 0.38, 0.12, 0.28], numeric={2, 3},
            ))

        story.append(kit.p("Payments received", kit.heading))
        rows = [
            [
                p.receipt_no or "—",
                local(p.paid_at),
                kit.two_lines(p.contact.full_name, p.contact.phone),
                (kit.two_lines("EcoCash", p.ecocash_txn)
                 if p.method == Payment.Method.ECOCASH and p.ecocash_txn
                 else p.get_method_display())
                if p.status != Payment.Status.REFUNDED
                else f"{p.get_method_display()} (refunded)",
                f"{p.currency} {amount(p.amount)}",
                _captured(p),
                (kit.two_lines(_name(p.verified_by), local(p.verified_at)) if p.verified_at
                 else ("Not yet handed in" if p.method == Payment.Method.CASH else "—")),
            ]
            for p in received
        ]
        if rows:
            story.append(kit.table(
                ["Receipt", "Paid", "Payer", "Method", "Amount", "Captured by", "Checked by"],
                rows, [0.17, 0.11, 0.18, 0.14, 0.11, 0.14, 0.15], numeric={4},
            ))
        else:
            story.append(kit.p("None yet."))

        if waiting_ecocash:
            story.append(kit.p("EcoCash waiting for the treasurer", kit.heading))
            story.append(kit.table(
                ["Payment", "Captured", "Payer", "Transaction ID", "Paid to", "Amount",
                 "Captured by"],
                [[p.reference, local(p.created_at), p.contact.full_name, p.ecocash_txn or "",
                  p.paid_to, f"{p.currency} {amount(p.amount)}", _name(p.recorded_by)]
                 for p in waiting_ecocash],
                [0.12, 0.13, 0.17, 0.18, 0.13, 0.11, 0.16], numeric={5},
            ))

        if rejected:
            story.append(kit.p("EcoCash not accepted", kit.heading))
            story.append(kit.table(
                ["Payment", "Amount", "Captured by", "Checked by", "Why"],
                [[p.reference, f"{p.currency} {amount(p.amount)}", _name(p.recorded_by),
                  _name(p.verified_by), p.verify_note]
                 for p in rejected],
                [0.12, 0.12, 0.16, 0.16, 0.44], numeric={1},
            ))

        if books and books["tenders"]:
            story.append(kit.p("The event's books, for context", kit.heading))
            story.append(kit.table(
                ["Currency", "Registration fees", "Collections", "Donations", "Income",
                 "Paid out", "Cash position"],
                [[t["tender"], amount(t["registrations"]),
                  amount(Decimal(t["collections_verified"]) + Decimal(t["collections_unverified"])),
                  amount(t["donations"]), amount(t["income"]), amount(t["paid"]),
                  amount(t["cash_position"])]
                 for t in books["tenders"]],
                [0.1, 0.16, 0.14, 0.14, 0.15, 0.15, 0.16], numeric={1, 2, 3, 4, 5, 6},
            ))
            story.append(kit.space(2))
            story.append(kit.p(
                "From the event's books. Registration fees here count settled payments, "
                "including cash an organiser has not yet handed in.", kit.small))

        from reportlab.platypus import KeepTogether

        story.append(KeepTogether([
            kit.space(26),
            kit.signatures("Prepared by — Treasurer", "Checked by — Events Team"),
            kit.space(10),
            kit.p(
                f"Produced by Mashava Ultra and recorded in the audit log as entry "
                f"#{getattr(entry, 'seq', '—')} (reference {reference}). Every payment above, "
                "and every check and correction made to it, is in that log with the name of "
                "the person who made it.", kit.small),
        ]))
        return story

    return documents.pdf(
        title="Treasurer's report",
        event=event,
        reference=reference,
        entry=entry,
        user=user,
        build=build,
    )


# -------------------------------------------------------------- spreadsheet --


def payments_spreadsheet(payments, *, event, entry, user, reference):
    columns = [
        ("Receipt", 16), ("Payment", 13), ("Captured", 17), ("Paid", 17),
        ("Payer", 24), ("Payer phone", 15), ("Attendees", 36), ("Method", 10),
        ("EcoCash ID", 20), ("Paid to", 15), ("Amount", 11), ("Currency", 9),
        ("Status", 11), ("Captured by", 20), ("Checked by", 20), ("Checked at", 17),
        ("Note", 30),
    ]
    rows = []
    for p in payments:
        attendees = ", ".join(item.registration.attendee.full_name for item in p.items.all())
        rows.append([
            p.receipt_no or "", p.reference, p.created_at, p.paid_at, p.contact.full_name,
            p.payer_phone or p.contact.phone, attendees, p.get_method_display(),
            p.ecocash_txn or "", p.paid_to, p.amount, p.currency, p.get_status_display(),
            _name(p.recorded_by) if p.recorded_by else "", _name(p.verified_by)
            if p.verified_by else "", p.verified_at, p.verify_note
            or ("" if p.received_note.startswith("poll:") else p.received_note),
        ])
    return documents.spreadsheet(
        title="Payments", event=event, reference=reference, entry=entry, user=user,
        columns=columns, rows=rows, sheet="Payments",
    )

