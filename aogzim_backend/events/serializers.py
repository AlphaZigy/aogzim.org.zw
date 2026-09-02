from rest_framework import serializers

from common.phone import InvalidPhone, normalise_phone
from common.serializers import HoneypotMixin

from .models import Event, Registration


class EventListSerializer(serializers.ModelSerializer):
    registration_open = serializers.BooleanField(read_only=True)
    closed_reason = serializers.CharField(read_only=True)

    class Meta:
        model = Event
        fields = [
            "slug",
            "title",
            "subtitle",
            "venue",
            "starts_on",
            "ends_on",
            "status",
            "registration_open",
            "closed_reason",
            "banner_image",
        ]


class EventDetailSerializer(EventListSerializer):
    """
    Adds the description and the form shape.

    `asks` tells the React form which optional sections to render, so adding a
    question to one event does not mean shipping a new build of the website.
    """

    asks = serializers.SerializerMethodField()

    class Meta(EventListSerializer.Meta):
        fields = EventListSerializer.Meta.fields + ["description", "fee_note", "asks"]

    def get_asks(self, obj):
        return {
            "accommodation": obj.asks_accommodation,
            "travel_dates": obj.asks_travel_dates,
            "dietary": obj.asks_dietary,
            "medical": obj.asks_medical,
            "emergency_contact": obj.asks_emergency_contact,
        }


class RegistrationSerializer(HoneypotMixin, serializers.ModelSerializer):
    class Meta:
        model = Registration
        fields = [
            "full_name",
            "phone",
            "email",
            "gender",
            "age_group",
            "assembly",
            "region",
            "arrival_date",
            "departure_date",
            "accommodation_needed",
            "dietary_needs",
            "medical_notes",
            "emergency_contact_name",
            "emergency_contact_phone",
            "website",
        ]

    def validate_phone(self, value):
        try:
            return normalise_phone(value)
        except InvalidPhone as error:
            raise serializers.ValidationError(str(error)) from error

    def validate(self, attrs):
        event = self.context["event"]

        # Checked before the event's own state: someone who is already on the
        # list must not be told the event is full — they are the reason it is.
        if Registration.objects.filter(event=event, phone=attrs["phone"]).exists():
            raise serializers.ValidationError(
                {
                    "phone": "This number is already registered for this event. "
                    "Use “Check my registration” to see its status."
                }
            )

        if not event.registration_open:
            raise serializers.ValidationError(event.closed_reason or "Registration is closed.")

        arrival, departure = attrs.get("arrival_date"), attrs.get("departure_date")
        if arrival and departure and departure < arrival:
            raise serializers.ValidationError(
                {"departure_date": "Departure cannot be before arrival."}
            )

        return attrs

    def create(self, validated_data):
        validated_data.pop("website", None)
        return Registration.objects.create(event=self.context["event"], **validated_data)

    def to_representation(self, instance):
        return RegistrationStatusSerializer(instance).data


class RegistrationStatusSerializer(serializers.ModelSerializer):
    """
    What the public lookup returns.

    Deliberately thin: this endpoint takes only a phone number, so it must not
    hand back an address book. Name, event and status are what someone needs to
    confirm they are registered.
    """

    event = serializers.CharField(source="event.title", read_only=True)
    event_slug = serializers.CharField(source="event.slug", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = Registration
        fields = ["reference", "full_name", "event", "event_slug", "status", "status_display", "created_at"]
