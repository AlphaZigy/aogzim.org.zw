"""Request and response shapes for payments."""

from rest_framework import serializers

from common.phone import InvalidPhone, normalise_phone

from .models import Payment, PaymentItem, PaymentTransaction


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
    """What an organiser submits when they have taken cash."""

    references = serializers.ListField(
        child=serializers.CharField(max_length=24), min_length=1, max_length=50
    )
    note = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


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

    class Meta:
        model = Payment
        fields = [
            "reference",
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
            "paid_at",
            "created_at",
            "items",
        ]
        read_only_fields = fields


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
