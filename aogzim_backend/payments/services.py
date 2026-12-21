"""
Taking money, and being sure of it afterwards.

Section 9.5 lists what this has to survive, and each line is a decision here:

* **The payment succeeds but the browser closes.** The callback settles it; if
  that never arrives, `refresh` asks Paynow directly. Neither depends on the
  member coming back.
* **The callback arrives twice.** `PaymentTransaction.provider_reference` is
  unique, so the second insert collides and the handler stops. `mark_paid` is
  idempotent on top of that, so even a race between two workers is harmless.
* **The callback arrives late, or out of order.** Statuses are recorded per
  message, not per transaction, so a "Paid" that arrives after a "Sent" is a
  new row and is processed. A payment already settled is not un-settled by a
  stale message.
* **The payment fails, or is reversed.** Registrations keep their details and
  go back to pending rather than being destroyed — the member usually tries
  again, and losing their details makes them start over.

The frontend is never trusted. Nothing in this module takes "paid" from a
browser; it comes from a verified callback, a server-side poll, or an organiser
recording cash under their own name.
"""

import logging

from django.db import IntegrityError, transaction
from django.utils import timezone

from registrations.models import Registration

from . import paynow
from .models import Payment, PaymentItem, PaymentTransaction

logger = logging.getLogger(__name__)


class PaymentRefused(Exception):
    """The payment cannot be started at all — nothing to pay, or already paid."""

    def __init__(self, message, code="refused"):
        super().__init__(message)
        self.message = message
        self.code = code


def outstanding(registrations):
    """The ones that still owe something, in a stable order."""
    return [
        registration
        for registration in registrations
        if registration.payment_status
        in {Registration.PaymentStatus.PENDING, Registration.PaymentStatus.FAILED}
        and registration.status != Registration.Status.CANCELLED
    ]


@transaction.atomic
def build_payment(*, event, contact, registrations, method, recorded_by=None):
    """
    Creates a payment covering these registrations, and nothing else.

    Section 9.4: one payment, many registrations — the family case. The amount
    is the sum of the locked prices on the registrations, never a figure the
    caller supplied, so a tampered request cannot pay $1 for a $40 booking.
    """
    payable = outstanding(registrations)
    if not payable:
        raise PaymentRefused("There is nothing outstanding on those registrations.", "settled")

    total = sum(registration.amount for registration in payable)
    if total <= 0:
        raise PaymentRefused("Those registrations cost nothing.", "free")

    payment = Payment.objects.create(
        event=event,
        contact=contact,
        method=method,
        amount=total,
        currency=event.currency,
        recorded_by=recorded_by,
    )
    PaymentItem.objects.bulk_create(
        [
            PaymentItem(payment=payment, registration=registration, amount=registration.amount)
            for registration in payable
        ]
    )
    return payment


@transaction.atomic
def start_online_payment(*, event, contact, registrations, return_url=None):
    """
    Creates the payment and hands it to Paynow, as one unit.

    Both together, because separately a gateway that refuses leaves a payment
    row behind for a transaction that never started — and that row then sits
    in the organiser's list as money outstanding that nobody ever owed. The
    atomic block rolls it back with the failure.
    """
    payment = build_payment(
        event=event,
        contact=contact,
        registrations=registrations,
        method=Payment.Method.ONLINE,
    )
    redirect_to = start_online(payment, return_url=return_url)
    return payment, redirect_to


def start_online(payment, *, return_url=None):
    """
    Hands the payment to Paynow and returns where to send the member.

    The transaction row is written before the redirect, so a callback that
    arrives while the member is still on Paynow's page has something to match.
    """
    description = f"{payment.event.name} — {payment.items.count()} registration(s)"

    browser_url, poll_url, raw = paynow.initiate(
        reference=payment.reference,
        amount=payment.amount,
        email=payment.contact.email,
        description=description,
        return_url=return_url,
    )

    PaymentTransaction.objects.create(
        payment=payment,
        provider="paynow",
        provider_reference=f"{payment.reference}:initiate",
        kind=PaymentTransaction.Kind.INITIATE,
        status_reported=raw.get("status", ""),
        amount_reported=payment.amount,
        signature_valid=True,
        processed=True,
        processed_at=timezone.now(),
        payload=dict(raw),
        note=f"poll: {poll_url}"[:300],
    )

    payment.received_note = f"poll:{poll_url}"[:300]
    payment.save(update_fields=["received_note", "updated_at"])
    return browser_url


def poll_url_of(payment):
    """
    Where to ask Paynow about this payment.

    Stored on the payment's note at initiation rather than in a column of its
    own: it is Paynow-specific, and a `paynow_poll_url` field on a
    gateway-agnostic model would be the first of several.
    """
    for record in payment.transactions.filter(kind=PaymentTransaction.Kind.INITIATE):
        url = record.payload.get("pollurl")
        if url:
            return url
    if payment.received_note.startswith("poll:"):
        return payment.received_note[len("poll:") :]
    return ""


def refresh(payment):
    """
    Asks Paynow what became of a payment, and applies the answer.

    This is the answer to "the member paid and closed the browser". It is safe
    to call as often as you like — the state machine below only moves forward.
    """
    url = poll_url_of(payment)
    if not url:
        return payment.status

    try:
        answer = paynow.poll(url)
    except paynow.PaynowError as error:
        logger.warning("Could not poll %s: %s", payment.reference, error)
        return payment.status

    apply_gateway_status(
        payment,
        status=answer.get("status", ""),
        provider_reference=answer.get("paynowreference") or payment.reference,
        payload=answer,
        kind=PaymentTransaction.Kind.POLL,
        signature_valid=True,
    )
    payment.refresh_from_db()
    return payment.status


def record_callback(data, *, signature_valid):
    """
    Processes one gateway callback. Returns `(payment, applied)`.

    `applied` is False when the message was a duplicate, or arrived for a
    payment that no longer needs it — both of which are ordinary, not errors.
    """
    reference = (data.get("reference") or "").strip()
    payment = Payment.objects.filter(reference=reference).select_related("event").first()

    if payment is None:
        # Recorded anyway. A callback for a reference we do not have is worth
        # keeping: it is either a bug or someone probing the endpoint, and
        # both are things to be able to look at later.
        _store(
            payment=None,
            provider_reference=f"unknown:{reference}:{data.get('paynowreference', '')}",
            data=data,
            signature_valid=signature_valid,
            note="No payment with that reference.",
        )
        return None, False

    if not signature_valid:
        _store(
            payment=payment,
            provider_reference=f"bad-hash:{payment.reference}:{timezone.now().timestamp()}",
            data=data,
            signature_valid=False,
            note="Hash did not verify — ignored.",
        )
        logger.warning("Callback for %s failed hash verification", payment.reference)
        return payment, False

    applied = apply_gateway_status(
        payment,
        status=data.get("status", ""),
        provider_reference=data.get("paynowreference") or payment.reference,
        payload=data,
        kind=PaymentTransaction.Kind.CALLBACK,
        signature_valid=True,
    )
    return payment, applied


@transaction.atomic
def apply_gateway_status(payment, *, status, provider_reference, payload, kind, signature_valid):
    """
    Records one gateway message and moves the payment if it should move.

    The idempotency key is the gateway's reference **and the status**, not the
    reference alone. Paynow reports a transaction several times as it
    progresses — Created, Sent, Paid — and keying on the reference alone would
    make the "Paid" that actually matters look like a duplicate of the
    "Created" that preceded it.
    """
    key = f"{provider_reference}:{(status or 'unknown').strip().lower()}"

    try:
        with transaction.atomic():
            record = PaymentTransaction.objects.create(
                payment=payment,
                provider="paynow",
                provider_reference=key,
                kind=kind,
                status_reported=status,
                amount_reported=_amount(payload),
                signature_valid=signature_valid,
                payload=dict(payload),
            )
    except IntegrityError:
        # The unique constraint did its job: this exact message has already
        # been processed. This is the guarantee, not a fallback.
        logger.info("Duplicate gateway message ignored: %s", key)
        return False

    result = paynow.outcome(status)

    if result == "paid":
        _check_amount(payment, payload)
        payment.mark_paid(note=f"Paynow {provider_reference}")
    elif result == "failed":
        payment.mark_failed(note=f"Paynow {status}")
    elif result == "refunded":
        payment.refund(note=f"Paynow {status}")

    record.mark_processed(f"{status} -> {result}")
    return result != "pending"


@transaction.atomic
def record_cash(*, event, contact, registrations, organiser, note="", request=None):
    """
    Section 9.3 — cash is an organiser action, and the organiser is named.

    A member cannot mark themselves paid by choosing Cash and walking away.
    This is only ever reached through an endpoint gated on
    `payments.record_cash`, and the audit entry the caller writes carries the
    organiser's name.
    """
    payment = build_payment(
        event=event,
        contact=contact,
        registrations=registrations,
        method=Payment.Method.CASH,
        recorded_by=organiser,
    )

    PaymentTransaction.objects.create(
        payment=payment,
        provider="cash",
        provider_reference=f"cash:{payment.reference}",
        kind=PaymentTransaction.Kind.MANUAL,
        status_reported="Received",
        amount_reported=payment.amount,
        signature_valid=True,
        processed=True,
        processed_at=timezone.now(),
        payload={
            "received_by": organiser.get_full_name(),
            "note": note,
            "ip": _client_ip(request),
        },
    )

    payment.mark_paid(note=note or f"Cash received by {organiser.get_full_name()}")
    return payment


# ------------------------------------------------------------------ helpers --


def _store(*, payment, provider_reference, data, signature_valid, note):
    """Writes a transaction row that will not be acted on."""
    try:
        PaymentTransaction.objects.create(
            payment=payment,
            provider="paynow",
            provider_reference=provider_reference[:120],
            kind=PaymentTransaction.Kind.CALLBACK,
            status_reported=data.get("status", ""),
            amount_reported=_amount(data),
            signature_valid=signature_valid,
            processed=True,
            processed_at=timezone.now(),
            note=note,
            payload=dict(data),
        )
    except IntegrityError:
        pass


def _amount(payload):
    try:
        return round(float(payload.get("amount")), 2)
    except (TypeError, ValueError):
        return None


def _check_amount(payment, payload):
    """
    Notices when the gateway settled a different figure than we asked for.

    It does not refuse the payment — the money has moved, and refusing to
    record it would leave the books further from the truth, not closer. It
    logs loudly, because a mismatch is either a partial payment or a bug and
    both need a person.
    """
    reported = _amount(payload)
    if reported is None:
        return
    if abs(reported - float(payment.amount)) > 0.01:
        logger.error(
            "Paynow settled %s for %s, which is %s. Reconcile this.",
            reported,
            payment.reference,
            payment.amount,
        )


def _client_ip(request):
    if request is None:
        return None
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR") or None
