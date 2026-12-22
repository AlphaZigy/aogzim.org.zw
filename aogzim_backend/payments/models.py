"""
Money.

Section 9.5 lists what this subsystem has to survive: the payment succeeds but
the browser closes; the callback arrives twice; it arrives late; it arrives out
of order; the payment fails; the payment is reversed. None of those may corrupt
a registration record. Three decisions carry that weight:

* **A payment is separate from a registration.** One payment covers several
  registrations through `PaymentItem`, because a parent pays once for three
  children (9.4).
* **The gateway's reference is unique.** `PaymentTransaction.provider_reference`
  carries a database constraint, so a callback delivered twice cannot become
  two payments no matter how the request races (9.2). Verification happens
  inside the request; shared hosting has no worker to defer it to.
* **The frontend never says a payment succeeded.** Only a verified callback,
  or an organiser recording cash under their own name, moves a payment to
  PAID — and only that moves the registrations to CONFIRMED.
"""

import secrets

from django.conf import settings
from django.db import models, transaction
from django.utils import timezone

REFERENCE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


class ReceivingNumber(models.Model):
    """
    The EcoCash number members pay into, and since when.

    It changes — a new treasurer, a new line — so it is a dated history, never
    one editable field: a payment from March must still say which number it
    went to after the number changes in May. Nothing here is edited or
    deleted; a new number is a new row, in force from its date.

    Church-wide when `event` is empty. An event may have its own, which then
    applies to that event instead.
    """

    event = models.ForeignKey(
        "events.Event",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="receiving_numbers",
        help_text="Empty for the church-wide number.",
    )
    number = models.CharField(max_length=40)
    account_name = models.CharField(
        max_length=150, help_text="The name EcoCash shows the payer, so they know it is right."
    )
    in_use_from = models.DateTimeField(default=timezone.now, db_index=True)
    note = models.CharField(max_length=300, blank=True)
    set_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="receiving_numbers_set",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-in_use_from", "-id"]

    def __str__(self):
        scope = self.event.code if self.event_id else "church-wide"
        return f"{self.number} ({self.account_name}, {scope}, from {self.in_use_from:%Y-%m-%d})"

    def save(self, *args, **kwargs):
        from common.phone import try_normalise

        self.number = try_normalise(self.number) if self.number else ""
        super().save(*args, **kwargs)

    @classmethod
    def in_force(cls, event=None, when=None):
        """The number in use for `event` at `when`: its own if it has one, else the church's."""
        when = when or timezone.now()
        current = cls.objects.filter(in_use_from__lte=when)
        if event is not None:
            own = current.filter(event=event).first()
            if own:
                return own
        return current.filter(event__isnull=True).first()


class Payment(models.Model):
    class Method(models.TextChoices):
        ONLINE = "online", "Online"
        CASH = "cash", "Cash"
        ECOCASH = "ecocash", "EcoCash"
        BANK = "bank", "Bank transfer"
        WAIVED = "waived", "Waived"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PAID = "paid", "Paid"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"
        REFUNDED = "refunded", "Refunded"

    reference = models.CharField(max_length=20, unique=True, editable=False, db_index=True)
    event = models.ForeignKey("events.Event", on_delete=models.PROTECT, related_name="payments")
    contact = models.ForeignKey(
        "registrations.Contact", on_delete=models.PROTECT, related_name="payments"
    )

    method = models.CharField(max_length=10, choices=Method, default=Method.ONLINE)
    status = models.CharField(max_length=10, choices=Status, default=Status.PENDING, db_index=True)

    amount = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=3, default="USD")

    # Who took the money, when it was cash. Section 9.3: a member cannot mark
    # themselves paid, and the organiser who says they did is named.
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="payments_recorded",
    )
    received_note = models.CharField(max_length=300, blank=True)

    # --- EcoCash ------------------------------------------------------------
    # The transaction ID from the payer's EcoCash message. Unique across the
    # whole system: the same SMS cannot be claimed for two payments, by two
    # organisers or by one twice. Null rather than blank when absent, because
    # MySQL enforces uniqueness on NULLs only by ignoring them.
    ecocash_txn = models.CharField(
        "EcoCash transaction ID", max_length=40, null=True, blank=True, unique=True
    )
    payer_phone = models.CharField(max_length=40, blank=True)
    # The number it was paid to, copied at capture — the receiving number
    # changes over time, and this payment's must not change with it.
    paid_to = models.CharField(max_length=40, blank=True)
    receiving_number = models.ForeignKey(
        ReceivingNumber, on_delete=models.PROTECT, null=True, blank=True, related_name="payments"
    )

    # A treasurer checks an EcoCash payment against the statement before it
    # counts. Somebody other than whoever captured it.
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="payments_verified",
    )
    verified_at = models.DateTimeField(null=True, blank=True)
    verify_note = models.CharField(max_length=300, blank=True)

    # Numbered when the money is received, counting up per event without
    # gaps the system made: EVENTCODE-R0001.
    receipt_no = models.CharField(max_length=30, null=True, blank=True, unique=True)
    receipt_seq = models.PositiveIntegerField(null=True, blank=True, editable=False)

    paid_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["event", "status"])]
        constraints = [
            models.UniqueConstraint(fields=["event", "receipt_seq"], name="one_payment_receipt_number")
        ]

    def __str__(self):
        return f"{self.reference} {self.currency} {self.amount} ({self.get_status_display()})"

    def save(self, *args, **kwargs):
        if not self.reference:
            self.reference = self.generate_reference()
        super().save(*args, **kwargs)

    def generate_reference(self):
        for _ in range(30):
            candidate = "PAY-" + "".join(secrets.choice(REFERENCE_ALPHABET) for _ in range(6))
            if not Payment.objects.filter(reference=candidate).exists():
                return candidate
        raise RuntimeError("Could not allocate a unique payment reference.")

    @property
    def registrations(self):
        from registrations.models import Registration

        return Registration.objects.filter(payment_items__payment=self)

    def issue_receipt(self):
        """
        Gives the payment the event's next receipt number, once.

        Taken under a lock on the event row, so two desks settling at the same
        moment cannot hand out one number twice; the unique constraint behind
        it would refuse that anyway. Counted from the highest number issued,
        not from a count, so a removed row can never cause a repeat.
        """
        from events.models import Event

        if self.receipt_no or self.method == self.Method.WAIVED:
            return  # numbered already, or no money changed hands
        event =Event.objects.select_for_update().get(pk=self.event_id)
        highest = (
            Payment.objects.filter(event_id=self.event_id)
            .aggregate(models.Max("receipt_seq"))["receipt_seq__max"]
            or 0
        )
        self.receipt_seq = highest + 1
        self.receipt_no = f"{event.code or 'EV' + str(event.pk)}-R{self.receipt_seq:04d}"

    # --- the only two ways a payment becomes PAID --------------------------

    @transaction.atomic
    def mark_paid(self, when=None, note=""):
        """
        Settles the payment and confirms everything it covers.

        Idempotent on purpose. A late callback that arrives after a cash
        record, or a duplicate that slipped past the transaction check, finds
        the payment already paid and changes nothing.
        """
        from registrations.models import Registration

        if self.status == self.Status.PAID:
            return False

        self.status = self.Status.PAID
        self.paid_at = when or timezone.now()
        if note:
            self.received_note = note[:300]
        self.issue_receipt()
        self.save(
            update_fields=[
                "status", "paid_at", "received_note", "receipt_no", "receipt_seq", "updated_at"
            ]
        )

        for item in self.items.select_related("registration"):
            registration = item.registration
            registration.payment_status = Registration.PaymentStatus.PAID
            registration.save(update_fields=["payment_status"])
            registration.confirm()
        return True

    @transaction.atomic
    def mark_failed(self, note=""):
        from registrations.models import Registration

        if self.status in {self.Status.PAID, self.Status.REFUNDED}:
            return False
        self.status = self.Status.FAILED
        if note:
            self.received_note = note[:300]
        self.save(update_fields=["status", "received_note", "updated_at"])

        # The registrations stay PENDING rather than being destroyed: the
        # member usually tries again, and losing their details would make them
        # start over.
        for item in self.items.select_related("registration"):
            item.registration.payment_status = Registration.PaymentStatus.FAILED
            item.registration.save(update_fields=["payment_status"])
        return True

    @transaction.atomic
    def refund(self, note=""):
        from registrations.models import Registration

        if self.status != self.Status.PAID:
            return False
        self.status = self.Status.REFUNDED
        if note:
            self.received_note = note[:300]
        self.save(update_fields=["status", "received_note", "updated_at"])

        for item in self.items.select_related("registration"):
            registration = item.registration
            registration.payment_status = Registration.PaymentStatus.REFUNDED
            registration.save(update_fields=["payment_status"])
        return True


class PaymentItem(models.Model):
    """
    The join that lets one payment cover several registrations.

    The amount is per line rather than only on the payment, so a $40 family
    payment still reconciles to $20 + $10 + $10 when someone asks what a
    particular child was charged.
    """

    payment = models.ForeignKey(Payment, on_delete=models.CASCADE, related_name="items")
    registration = models.ForeignKey(
        "registrations.Registration", on_delete=models.PROTECT, related_name="payment_items"
    )
    amount = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        unique_together = [("payment", "registration")]
        ordering = ["id"]

    def __str__(self):
        return f"{self.registration.reference}: {self.amount}"


class PaymentTransaction(models.Model):
    """
    One message from the gateway, stored exactly as it arrived.

    `provider_reference` is unique, and that constraint is the idempotency
    guarantee: a webhook delivered twice hits it on the second insert and the
    handler treats the collision as "already processed" rather than paying the
    registration twice. The raw payload is kept because a dispute six months
    later is argued from what the gateway actually said, not from what we
    concluded.
    """

    class Kind(models.TextChoices):
        INITIATE = "initiate", "Initiated"
        CALLBACK = "callback", "Gateway callback"
        POLL = "poll", "Status poll"
        MANUAL = "manual", "Manual entry"

    payment = models.ForeignKey(
        Payment, on_delete=models.CASCADE, related_name="transactions", null=True, blank=True
    )
    provider = models.CharField(max_length=40, default="paynow")
    provider_reference = models.CharField(
        max_length=120,
        unique=True,
        help_text="The gateway's own identifier for this message. Unique, and "
        "that is what makes a repeated callback harmless.",
    )
    kind = models.CharField(max_length=10, choices=Kind, default=Kind.CALLBACK)

    status_reported = models.CharField(max_length=40, blank=True)
    amount_reported = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True
    )
    signature_valid = models.BooleanField(default=False)
    processed = models.BooleanField(default=False)
    processed_at = models.DateTimeField(null=True, blank=True)
    note = models.CharField(max_length=300, blank=True)

    payload = models.JSONField(default=dict, blank=True)
    received_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-received_at"]

    def __str__(self):
        return f"{self.provider} {self.provider_reference} ({self.status_reported})"

    def mark_processed(self, note=""):
        self.processed = True
        self.processed_at = timezone.now()
        if note:
            self.note = note[:300]
        self.save(update_fields=["processed", "processed_at", "note"])
