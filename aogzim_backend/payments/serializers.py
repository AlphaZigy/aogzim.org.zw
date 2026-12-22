"""Request and response shapes for payments."""

from rest_framework import serializers

from common.phone import InvalidPhone, normalise_phone

from .models import Payment, PaymentItem, PaymentTransaction, ReceivingNumber


class ReferencesSerializer(serializers.Serializer):
    """
    Which registrations to pay for, and the number that owns them.

    The phone is what scopes this. These endpoints are unauthenticated —
    members have no account — so without it anyone could initiate a payment
    against a reference they guessed, or read another family's balance. It is
    the same rule as the status check: a number returns only what was
    registered under it.
    """

    references = serializers.ListField(
        child=serializers.CharField(max_length=24), min_length=1, max_length=20
    )
    phone = serializers.CharField(max_length=40)

    def validate_phone(self, value):
        try:
            return normalise_phone(value)
        except InvalidPhone as error:
            raise serializers.ValidationError(str(error)) from error


class CashSerializer(serializers.Serializer):
    """
    What an organiser submits when they have been paid: cash in hand, or an
    EcoCash message the payer shows them.
    """

    references = serializers.ListField(
        child=serializers.CharField(max_length=24), min_length=1, max_length=50
    )
    method = serializers.ChoiceField(
        choices=[Payment.Method.CASH, Payment.Method.ECOCASH], default=Payment.Method.CASH
    )
    ecocash_txn = serializers.CharField(max_length=60, required=False, allow_blank=True, default="")
    payer_phone = serializers.CharField(max_length=40, required=False, allow_blank=True, default="")
    note = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")

    def validate_payer_phone(self, value):
        if not value:
            return ""
        try:
            return normalise_phone(value)
        except InvalidPhone as error:
            raise serializers.ValidationError(str(error)) from error

    def validate(self, data):
        if data["method"] == Payment.Method.ECOCASH and not data["ecocash_txn"].strip():
            raise serializers.ValidationError(
                {"ecocash_txn": "Enter the transaction ID from the payer's EcoCash message."}
            )
        return data


class VerifySerializer(serializers.Serializer):
    references = serializers.ListField(
        child=serializers.CharField(max_length=20), min_length=1, max_length=200
    )
    note = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


class ReceivingNumberSerializer(serializers.ModelSerializer):
    set_by_name = serializers.CharField(source="set_by.full_name", read_only=True, default="")
    church_wide = serializers.SerializerMethodField()
    payments = serializers.SerializerMethodField()

    class Meta:
        model = ReceivingNumber
        fields = ["id", "number", "account_name", "in_use_from", "note", "set_by_name",
                  "church_wide", "payments", "created_at"]
        read_only_fields = ["id", "set_by_name", "church_wide", "payments", "created_at"]
        extra_kwargs = {"in_use_from": {"required": False}}

    def get_church_wide(self, number):
        return number.event_id is None

    def get_payments(self, number):
        return getattr(number, "payment_count", None)

    def validate_number(self, value):
        try:
            return normalise_phone(value)
        except InvalidPhone as error:
            raise serializers.ValidationError(str(error)) from error


class PaymentItemSerializer(serializers.ModelSerializer):
    reference = serializers.CharField(source="registration.reference", read_only=True)
    attendee_name = serializers.CharField(
        source="registration.attendee.full_name", read_only=True
    )
    category_name = serializers.CharField(source="registration.category.name", read_only=True)

    class Meta:
        model = PaymentItem
        fields = ["reference", "attendee_name", "category_name", "amount"]


class PaymentSerializer(serializers.ModelSerializer):
    """
    One payment, as both the member and an organiser see it.

    Deliberately the same shape for both. There is nothing on a payment that
    is safe for an organiser and not for the person whose money it was —
    section 10.1's finance gating is about *which payments you may list*, not
    about hiding fields from the payer.
    """

    items = PaymentItemSerializer(many=True, read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    method_display = serializers.CharField(source="get_method_display", read_only=True)
    contact_name = serializers.CharField(source="contact.full_name", read_only=True)
    contact_phone = serializers.CharField(source="contact.phone", read_only=True)
    event_name = serializers.CharField(source="event.name", read_only=True)
    recorded_by_name = serializers.CharField(
        source="recorded_by.full_name", read_only=True, default=""
    )
    verified_by_name = serializers.CharField(
        source="verified_by.full_name", read_only=True, default=""
    )
    needs_verification = serializers.SerializerMethodField()

    class Meta:
        model = Payment
        fields = [
            "reference",
            "receipt_no",
            "event_name",
            "contact_name",
            "contact_phone",
            "method",
            "method_display",
            "status",
            "status_display",
            "amount",
            "currency",
            "recorded_by_name",
            "ecocash_txn",
            "payer_phone",
            "paid_to",
            "verified_by_name",
            "verified_at",
            "verify_note",
            "needs_verification",
            "received_note",
            "paid_at",
            "created_at",
            "items",
        ]
        read_only_fields = fields

    def get_needs_verification(self, payment):
        from .services import needs_verification

        return needs_verification(payment)

    def to_representation(self, payment):
        data = super().to_representation(payment)
        # The Paynow poll address lives in this note; it is plumbing, not news.
        if data.get("received_note", "").startswith("poll:"):
            data["received_note"] = ""
        return data


class TransactionSerializer(serializers.ModelSerializer):
    """
    The gateway's own messages.

    Organiser-only, and the payload is included: a dispute six months later is
    argued from what Paynow actually said, not from what we concluded.
    """

    class Meta:
        model = PaymentTransaction
        fields = [
            "received_at",
            "provider",
            "provider_reference",
            "kind",
            "status_reported",
            "amount_reported",
            "signature_valid",
            "processed",
            "note",
            "payload",
        ]
        read_only_fields = fields
