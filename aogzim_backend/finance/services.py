"""
The rules of the books, in one place.

The views translate HTTP into calls here and back; nothing in this module
knows about requests. That keeps every rule — two people, no overpayment,
nothing deleted — testable on its own and impossible for a new endpoint to
forget.
"""

from decimal import Decimal

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.utils import timezone

from events.models import Event

from .models import BudgetLine, Collection, CollectionAmount, Donation, Payout, tender_codes


class Refused(Exception):
    """A request the rules turn down, with a reason a person can act on."""

    def __init__(self, message, code="refused"):
        super().__init__(message)
        self.message = message
        self.code = code


def _two_person():
    return getattr(settings, "FINANCE_TWO_PERSON", True)


def check_tender(tender):
    if tender not in tender_codes():
        raise Refused(
            f"{tender or 'That'} is not a tender this system counts in. "
            f"Use one of {', '.join(tender_codes())}.",
            "tender",
        )


def _void(record, user, reason):
    if record.is_void:
        raise Refused("That entry is already void.", "void")
    reason = (reason or "").strip()
    if not reason:
        raise Refused("Say why it is being voided — the reason stays on the record.", "reason")
    record.voided_at = timezone.now()
    record.voided_by = user
    record.void_reason = reason[:300]
    record.save(update_fields=["voided_at", "voided_by", "void_reason"])
    return record


# --------------------------------------------------------------- collections --


def record_collection(*, event, user, day, session, kind, amounts, note="", counted_by="", client_id=None):
    """
    Records one service's collection. `amounts` is {tender: Decimal}; zero
    and empty tenders are dropped, and at least one must remain.

    Idempotent on `client_id`: the same submission twice is one collection.
    """
    if client_id:
        existing = Collection.objects.filter(client_id=client_id).first()
        if existing:
            if existing.event_id != event.pk:
                raise Refused("That submission belongs to another event.", "client_id")
            return existing, False

    lines = {}
    for tender, value in (amounts or {}).items():
        if value in (None, ""):
            continue
        check_tender(tender)
        value = Decimal(str(value))
        if value < 0:
            raise Refused("Amounts cannot be negative.", "amount")
        if value > 0:
            lines[tender] = value
    if not lines:
        raise Refused("Enter the amount for at least one tender.", "amount")

    try:
        with transaction.atomic():
            collection = Collection.objects.create(
                event=event,
                day=day,
                session=session,
                kind=kind,
                note=note[:300],
                counted_by=counted_by[:200],
                recorded_by=user,
                **({"client_id": client_id} if client_id else {}),
            )
            CollectionAmount.objects.bulk_create(
                CollectionAmount(collection=collection, tender=t, amount=a) for t, a in lines.items()
            )
    except IntegrityError:
        # Two copies of the same submission raced; the other one won.
        if client_id and Collection.objects.filter(client_id=client_id).exists():
            return Collection.objects.get(client_id=client_id), False
        raise
    return collection, True


def verify_collection(collection, user):
    """The second person confirms the count. After this the entry is final."""
    with transaction.atomic():
        collection = Collection.objects.select_for_update().get(pk=collection.pk)
        if collection.is_void:
            raise Refused("A void collection cannot be verified.", "void")
        if collection.verified_at:
            raise Refused("That collection is already verified.", "verified")
        if _two_person() and collection.recorded_by_id == user.pk:
            raise Refused(
                "You recorded this collection, so someone else must verify it.", "two_person"
            )
        collection.verified_by = user
        collection.verified_at = timezone.now()
        collection.save(update_fields=["verified_by", "verified_at"])
    return collection


def void_collection(collection, user, reason):
    return _void(collection, user, reason)


# ----------------------------------------------------------------- donations --


def _next_receipt_no(event):
    """
    EVENTCODE-D0001, counting up per event.

    Taken under a lock on the event row, so two desks recording at the same
    moment cannot hand out the same number.
    """
    Event.objects.select_for_update().filter(pk=event.pk).first()
    # Donations are voided, never deleted, so the count only ever grows and
    # the next number is always free.
    number = Donation.objects.filter(event=event).count() + 1
    return f"{event.code}-D{number:04d}"


def record_donation(*, event, user, kind, donor_name, description, donor_phone="",
                    instructions="", amount=None, tender="", client_id=None):
    if client_id:
        existing = Donation.objects.filter(client_id=client_id).first()
        if existing:
            if existing.event_id != event.pk:
                raise Refused("That submission belongs to another event.", "client_id")
            return existing, False

    amount = Decimal(str(amount)) if amount not in (None, "") else None
    if amount is not None and amount <= 0:
        raise Refused("An amount, when given, must be more than zero.", "amount")
    if kind == Donation.Kind.MONEY and amount is None:
        raise Refused("Enter how much was given.", "amount")
    if amount is not None:
        check_tender(tender)
    else:
        tender = ""

    try:
        with transaction.atomic():
            donation = Donation.objects.create(
                event=event,
                receipt_no=_next_receipt_no(event),
                kind=kind,
                donor_name=donor_name.strip()[:150],
                donor_phone=donor_phone.strip()[:30],
                description=description.strip()[:300],
                instructions=instructions.strip()[:300],
                amount=amount,
                tender=tender,
                recorded_by=user,
                **({"client_id": client_id} if client_id else {}),
            )
    except IntegrityError:
        if client_id and Donation.objects.filter(client_id=client_id).exists():
            return Donation.objects.get(client_id=client_id), False
        raise
    return donation, True


def void_donation(donation, user, reason):
    return _void(donation, user, reason)


# -------------------------------------------------------------------- budget --


def _amount(quantity, unit_cost):
    return (Decimal(str(quantity)) * Decimal(str(unit_cost))).quantize(Decimal("0.01"))


def propose_line(*, event, user, category, description, unit_cost, tender, quantity=1,
                 unit="", supplier="", note=""):
    check_tender(tender)
    amount = _amount(quantity, unit_cost)
    if Decimal(str(quantity)) <= 0 or amount <= 0:
        raise Refused("Quantity and cost must both be more than zero.", "amount")
    return BudgetLine.objects.create(
        event=event,
        category=category,
        description=description.strip()[:200],
        supplier=supplier.strip()[:150],
        quantity=quantity,
        unit=unit.strip()[:20],
        unit_cost=unit_cost,
        tender=tender,
        amount=amount,
        note=note.strip()[:300],
        proposed_by=user,
    )


EDITABLE = ("category", "description", "supplier", "quantity", "unit", "unit_cost", "tender", "note")


def update_line(line, changes):
    """
    Changes a line still waiting for a decision. An approved figure is what
    the approver agreed to; changing it afterwards would make the approval
    mean nothing, so a changed need is a new line.
    """
    with transaction.atomic():
        line = BudgetLine.objects.select_for_update().get(pk=line.pk)
        if line.is_void:
            raise Refused("That line is void.", "void")
        if line.status != BudgetLine.Status.PROPOSED:
            raise Refused(
                f"That line is {line.get_status_display().lower()} and can no longer be "
                "changed. Propose a new line for the difference.",
                "decided",
            )
        before = {field: str(getattr(line, field)) for field in EDITABLE}
        for field in EDITABLE:
            if field in changes:
                setattr(line, field, changes[field])
        check_tender(line.tender)
        line.amount = _amount(line.quantity, line.unit_cost)
        if Decimal(str(line.quantity)) <= 0 or line.amount <= 0:
            raise Refused("Quantity and cost must both be more than zero.", "amount")
        line.save()
        after = {field: str(getattr(line, field)) for field in EDITABLE}
    return line, {k: [before[k], after[k]] for k in EDITABLE if before[k] != after[k]}


def decide_line(line, user, approve, note=""):
    with transaction.atomic():
        line = BudgetLine.objects.select_for_update().get(pk=line.pk)
        if line.is_void:
            raise Refused("That line is void.", "void")
        if line.status != BudgetLine.Status.PROPOSED:
            raise Refused(f"That line is already {line.get_status_display().lower()}.", "decided")
        if _two_person() and line.proposed_by_id == user.pk:
            raise Refused(
                "You proposed this line, so someone else must approve or reject it.",
                "two_person",
            )
        if not approve and not note.strip():
            raise Refused("Say why it is rejected, so whoever proposed it knows.", "reason")
        line.status = BudgetLine.Status.APPROVED if approve else BudgetLine.Status.REJECTED
        line.decided_by = user
        line.decided_at = timezone.now()
        line.decision_note = note.strip()[:300]
        line.save(update_fields=["status", "decided_by", "decided_at", "decision_note"])
    return line


def void_line(line, user, reason):
    with transaction.atomic():
        line = BudgetLine.objects.select_for_update().get(pk=line.pk)
        if line.payouts.live().exists():
            raise Refused(
                "Money has been paid against this line. Void those payments first.", "paid"
            )
        return _void(line, user, reason)


# ------------------------------------------------------------------- payouts --


def pay(*, line, user, amount, method, paid_to, paid_on, reference="", client_id=None):
    """
    Pays against an approved line, never past what was approved.

    The line is locked while the total is checked, so two treasurers paying
    the same supplier at once cannot both get under the limit.
    """
    if client_id:
        existing = Payout.objects.filter(client_id=client_id).first()
        if existing:
            if existing.line_id != line.pk:
                raise Refused("That submission belongs to another line.", "client_id")
            return existing, False

    amount = Decimal(str(amount))
    if amount <= 0:
        raise Refused("The amount must be more than zero.", "amount")
    if not (paid_to or "").strip():
        raise Refused("Say who was paid.", "paid_to")

    try:
        with transaction.atomic():
            line = BudgetLine.objects.select_for_update().get(pk=line.pk)
            if line.is_void:
                raise Refused("That line is void.", "void")
            if line.status != BudgetLine.Status.APPROVED:
                raise Refused("Only an approved line can be paid.", "not_approved")
            paid = line.payouts.live().aggregate(total=Sum("amount"))["total"] or Decimal(0)
            remaining = line.amount - paid
            if amount > remaining:
                raise Refused(
                    f"That is more than is left on the line: {line.tender} {remaining} of "
                    f"{line.amount} remains. Propose a new line for the extra.",
                    "overpaid",
                )
            payout = Payout.objects.create(
                line=line,
                amount=amount,
                method=method,
                paid_to=paid_to.strip()[:150],
                paid_on=paid_on,
                reference=reference.strip()[:100],
                paid_by=user,
                **({"client_id": client_id} if client_id else {}),
            )
    except IntegrityError:
        if client_id and Payout.objects.filter(client_id=client_id).exists():
            return Payout.objects.get(client_id=client_id), False
        raise
    return payout, True


def void_payout(payout, user, reason):
    return _void(payout, user, reason)


# ------------------------------------------------------------------- summary --


def money(value):
    """Always two places, so "40", "40.0" and "40.00" never reach a screen as different."""
    return str(Decimal(value or 0).quantize(Decimal("0.01")))



def variance(event, books=None):
    """
    Target, projected and actual, per tender — the three numbers a treasurer
    and the events team compare after an event, and the gaps between them.

    Spending:  target (set before), projected (approved budget lines),
               actual (paid out).
    Income:    target (set before), projected (received so far plus
               registration fees still owed), actual (received).

    Each tender stands alone: there are no exchange rates in these books.
    """
    from registrations.models import Registration

    from .models import BudgetTarget

    books = books or summary(event)
    targets = {t.tender: t for t in BudgetTarget.objects.filter(event=event)}
    owed = Decimal(0)
    if event.payment_required:
        owed = (
            Registration.objects.filter(event=event)
            .exclude(status=Registration.Status.CANCELLED)
            .filter(payment_status__in=[Registration.PaymentStatus.PENDING, Registration.PaymentStatus.FAILED])
            .aggregate(total=Sum("amount"))["total"]
            or Decimal(0)
        )

    rows = {r["tender"]: r for r in books["tenders"]}
    order = {code: index for index, code in enumerate(tender_codes())}
    tenders_used = set(rows) | set(targets) | ({event.currency} if owed else set())

    def gap(a, b):
        return money(Decimal(a) - Decimal(b)) if a is not None and b is not None else None

    def share(a, b):
        b = Decimal(b or 0)
        return round(float((Decimal(a) - b) / b * 100), 1) if b else None

    result = []
    for tender in sorted(tenders_used, key=lambda t: (order.get(t, 99), t)):
        row = rows.get(tender, {})
        target = targets.get(tender)
        actual_in = Decimal(row.get("income", 0))
        projected_in = actual_in + (owed if tender == event.currency else 0)
        actual_out = Decimal(row.get("paid", 0))
        projected_out = Decimal(row.get("budget_approved", 0))
        target_in = target.income if target else None
        target_out = target.spend if target else None
        result.append(
            {
                "tender": tender,
                "income": {
                    "target": money(target_in) if target else None,
                    "projected": money(projected_in),
                    "actual": money(actual_in),
                    "projected_vs_target": gap(projected_in, target_in),
                    "actual_vs_projected": gap(actual_in, projected_in),
                    "actual_vs_target": gap(actual_in, target_in),
                    "actual_vs_target_pct": share(actual_in, target_in) if target else None,
                },
                "spend": {
                    "target": money(target_out) if target else None,
                    "projected": money(projected_out),
                    "proposed": row.get("budget_proposed", "0.00"),
                    "actual": money(actual_out),
                    "projected_vs_target": gap(projected_out, target_out),
                    "actual_vs_projected": gap(actual_out, projected_out),
                    "actual_vs_target": gap(actual_out, target_out),
                    "actual_vs_target_pct": share(actual_out, target_out) if target else None,
                    "over_target": bool(target and target_out and projected_out > target_out),
                },
                "net": {
                    "target": gap(target_in, target_out) if target else None,
                    "projected": money(projected_in - projected_out),
                    "actual": money(actual_in - actual_out),
                },
                "set_by": target.set_by.get_full_name() if target and target.set_by_id else "",
                "set_at": target.set_at.isoformat() if target else None,
            }
        )
    return result


def set_target(*, event, tender, income, spend, user):
    from .models import BudgetTarget

    check_tender(tender)
    if income < 0 or spend < 0:
        raise Refused("A target cannot be negative.", "negative")
    target = BudgetTarget.objects.filter(event=event, tender=tender).first()
    before = (money(target.income), money(target.spend)) if target else None
    if target is None:
        target = BudgetTarget(event=event, tender=tender)
    target.income = income
    target.spend = spend
    target.set_by = user
    target.save()
    return target, before


def summary(event):
    """
    Money in and out for one event, per tender, never converted.

    Income is registration fees actually received, every live collection
    (verified and still waiting shown apart), and money donations. Goods are
    counted and their estimated value shown, but never added to cash.
    """
    from payments.models import Payment

    rows = {}

    def row(tender):
        return rows.setdefault(
            tender,
            {
                "tender": tender,
                "registrations": Decimal(0),
                "collections_verified": Decimal(0),
                "collections_unverified": Decimal(0),
                "donations": Decimal(0),
                "budget_proposed": Decimal(0),
                "budget_approved": Decimal(0),
                "paid": Decimal(0),
            },
        )

    fees = (
        Payment.objects.filter(event=event, status=Payment.Status.PAID)
        .exclude(method=Payment.Method.WAIVED)
        .values("currency")
        .annotate(total=Sum("amount"))
    )
    for entry in fees:
        row(entry["currency"])["registrations"] += entry["total"] or 0

    live_amounts = CollectionAmount.objects.filter(
        collection__event=event, collection__voided_at__isnull=True
    )
    for key, waiting in (("collections_verified", False), ("collections_unverified", True)):
        totals = (
            live_amounts.filter(collection__verified_at__isnull=waiting)
            .values("tender")
            .annotate(total=Sum("amount"))
        )
        for entry in totals:
            row(entry["tender"])[key] += entry["total"] or 0

    gifts = (
        Donation.objects.live()
        .filter(event=event, kind=Donation.Kind.MONEY)
        .values("tender")
        .annotate(total=Sum("amount"))
    )
    for entry in gifts:
        row(entry["tender"])["donations"] += entry["total"] or 0

    lines = (
        BudgetLine.objects.live()
        .filter(event=event, status__in=[BudgetLine.Status.PROPOSED, BudgetLine.Status.APPROVED])
        .values("tender", "status")
        .annotate(total=Sum("amount"))
    )
    for entry in lines:
        key = "budget_approved" if entry["status"] == BudgetLine.Status.APPROVED else "budget_proposed"
        row(entry["tender"])[key] += entry["total"] or 0

    payouts = (
        Payout.objects.live()
        .filter(line__event=event)
        .values("line__tender")
        .annotate(total=Sum("amount"))
    )
    for entry in payouts:
        row(entry["line__tender"])["paid"] += entry["total"] or 0

    order = {code: index for index, code in enumerate(tender_codes())}
    result = []
    for data in sorted(rows.values(), key=lambda r: (order.get(r["tender"], 99), r["tender"])):
        income = (
            data["registrations"]
            + data["collections_verified"]
            + data["collections_unverified"]
            + data["donations"]
        )
        data["income"] = income
        data["owing"] = data["budget_approved"] - data["paid"]
        data["cash_position"] = income - data["paid"]
        data["after_commitments"] = income - data["budget_approved"]
        result.append({key: money(value) if isinstance(value, Decimal) else value for key, value in data.items()})

    goods = Donation.objects.live().filter(event=event, kind=Donation.Kind.GOODS)
    goods_value = goods.exclude(amount=None).values("tender").annotate(total=Sum("amount"))
    return {
        "tenders": result,
        "goods": {
            "count": goods.count(),
            "estimated": [
                {"tender": entry["tender"], "total": money(entry["total"])} for entry in goods_value
            ],
        },
        "waiting": {
            "collections_to_verify": Collection.objects.live()
            .filter(event=event, verified_at__isnull=True)
            .count(),
            "lines_to_decide": BudgetLine.objects.live()
            .filter(event=event, status=BudgetLine.Status.PROPOSED)
            .count(),
        },
    }
