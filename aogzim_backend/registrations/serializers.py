"""
Reading and writing registrations.

The write shape mirrors the specification's model rather than the form: one
contact, several attendees, each with their own category and answers. A
flatter payload — one registration per request — would work for one person and
fall apart for a parent registering three children, which is the case section
4.2 says the whole system exists to handle.
"""

from rest_framework import serializers

from events.models import EventCategory
from org.models import Assembly, Region

from .models import Attendee, Contact, Correction, Registration, RegistrationFieldValue


# ------------------------------------------------------------------- write --


class ContactInSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=150)
    phone = serializers.CharField(max_length=40)
    email = serializers.EmailField(max_length=254, required=False, allow_blank=True)

    def validate_phone(self, value):
        from common.phone import InvalidPhone, normalise_phone

        try:
            return normalise_phone(value)
        except InvalidPhone as error:
            raise serializers.ValidationError(str(error)) from error


class AttendeeInSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=150)
    gender = serializers.ChoiceField(
        choices=Attendee.Gender.choices, required=False, allow_blank=True
    )
    date_of_birth = serializers.DateField(required=False, allow_null=True)

    category = serializers.PrimaryKeyRelatedField(queryset=EventCategory.objects.all())
    region = serializers.PrimaryKeyRelatedField(
        queryset=Region.objects.filter(is_active=True), required=False, allow_null=True
    )
    assembly = serializers.PrimaryKeyRelatedField(
        queryset=Assembly.objects.filter(is_active=True), required=False, allow_null=True
    )

    # Their own, when they have one. Children usually do not, which is the
    # whole reason the contact holds the number instead.
    phone = serializers.CharField(max_length=40, required=False, allow_blank=True)
    email = serializers.EmailField(max_length=254, required=False, allow_blank=True)
    is_contact_person = serializers.BooleanField(required=False, default=False)

    # Answers to the administrator-defined questions, `{field_key: value}`.
    # Validated against the event in `registrations.fields`, which is the only
    # place that knows what this event asks.
    answers = serializers.DictField(required=False, default=dict)

    def validate(self, data):
        assembly, region = data.get("assembly"), data.get("region")
        if assembly and region and assembly.region_id != region.pk:
            raise serializers.ValidationError(
                {"assembly": f"{assembly.name} is not in {region.name}."}
            )
        # An assembly implies its region, so a form that only asked for the
        # assembly still produces a usable regional report.
        if assembly and not region:
            data["region"] = assembly.region
        return data


class RegisterSerializer(serializers.Serializer):
    contact = ContactInSerializer()
    attendees = AttendeeInSerializer(many=True)
    acknowledge_duplicates = serializers.BooleanField(required=False, default=False)

    # The honeypot. Hidden in the browser, so anything in it came from a
    # script; named for something a form filler would want to complete.
    website = serializers.CharField(required=False, allow_blank=True, default="")

    def validate_attendees(self, value):
        if not value:
            raise serializers.ValidationError("Add at least one attendee.")
        if len(value) > 20:
            raise serializers.ValidationError(
                "Twenty at a time is the limit. Submit the rest separately, or "
                "ask an organiser to enter them."
            )
        return value

    def validate_website(self, value):
        if value:
            raise serializers.ValidationError("This form was not filled in by a person.")
        return value


# -------------------------------------------------------------------- read --


class FieldValueSerializer(serializers.ModelSerializer):
    class Meta:
        model = RegistrationFieldValue
        fields = ["field_key", "field_label", "value"]


class RegistrationSerializer(serializers.ModelSerializer):
    """
    One registration, as the confirmation and the status check show it.

    Section 8.5 lists what a confirmation must return: registration number,
    attendee, event, category, both statuses, amount, date and contact.
    """

    attendee_name = serializers.CharField(source="attendee.full_name", read_only=True)
    contact_name = serializers.CharField(source="contact.full_name", read_only=True)
    contact_phone = serializers.CharField(source="contact.phone", read_only=True)
    event_name = serializers.CharField(source="event.name", read_only=True)
    event_slug = serializers.CharField(source="event.slug", read_only=True)
    category_name = serializers.CharField(source="category.name", read_only=True)
    region_name = serializers.CharField(source="region.name", read_only=True, default="")
    assembly_name = serializers.CharField(source="assembly.name", read_only=True, default="")
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    payment_status_display = serializers.CharField(
        source="get_payment_status_display", read_only=True
    )
    answers = FieldValueSerializer(source="field_values", many=True, read_only=True)

    class Meta:
        model = Registration
        fields = [
            "reference",
            "attendee_name",
            "contact_name",
            "contact_phone",
            "event_name",
            "event_slug",
            "category_name",
            "region_name",
            "assembly_name",
            "status",
            "status_display",
            "payment_status",
            "payment_status_display",
            "amount",
            "currency",
            "created_at",
            "answers",
        ]
        read_only_fields = fields


class StatusLookupSerializer(serializers.Serializer):
    phone = serializers.CharField(max_length=40)

    def validate_phone(self, value):
        from common.phone import InvalidPhone, normalise_phone

        try:
            return normalise_phone(value)
        except InvalidPhone as error:
            raise serializers.ValidationError(str(error)) from error


class OrganiserRegistrationSerializer(RegistrationSerializer):
    """
    The list an organiser works from — the same rows, plus who entered them,
    and the details a correction starts from.
    """

    created_by_name = serializers.CharField(
        source="created_by.full_name", read_only=True, default=""
    )
    gender = serializers.CharField(source="attendee.gender", read_only=True)
    date_of_birth = serializers.DateField(source="attendee.date_of_birth", read_only=True)
    attendee_phone = serializers.CharField(source="attendee.phone", read_only=True)
    attendee_email = serializers.CharField(source="attendee.email", read_only=True)
    contact_email = serializers.CharField(source="contact.email", read_only=True)
    corrections = serializers.SerializerMethodField()

    class Meta(RegistrationSerializer.Meta):
        fields = RegistrationSerializer.Meta.fields + [
            "id",
            "source",
            "created_by_name",
            "notes",
            "cancel_reason",
            "gender",
            "date_of_birth",
            "attendee_phone",
            "attendee_email",
            "contact_email",
            "region",
            "assembly",
            "corrections",
        ]
        read_only_fields = fields

    def get_corrections(self, registration):
        # Annotated by the list view; a single registration counts its own.
        count = getattr(registration, "correction_count", None)
        return count if count is not None else registration.corrections.count()


class CorrectionInSerializer(serializers.Serializer):
    """A correction: any of these, and why."""

    attendee_name = serializers.CharField(max_length=150, required=False)
    gender = serializers.ChoiceField(
        choices=Attendee.Gender.choices, required=False, allow_blank=True
    )
    date_of_birth = serializers.DateField(required=False, allow_null=True)
    attendee_phone = serializers.CharField(max_length=40, required=False, allow_blank=True)
    attendee_email = serializers.EmailField(max_length=254, required=False, allow_blank=True)
    contact_name = serializers.CharField(max_length=150, required=False)
    contact_email = serializers.EmailField(max_length=254, required=False, allow_blank=True)
    region = serializers.PrimaryKeyRelatedField(
        queryset=Region.objects.filter(is_active=True), required=False, allow_null=True
    )
    assembly = serializers.PrimaryKeyRelatedField(
        queryset=Assembly.objects.filter(is_active=True), required=False, allow_null=True
    )
    reason = serializers.CharField(max_length=300)


class CorrectionSerializer(serializers.ModelSerializer):
    made_by_name = serializers.CharField(source="made_by.full_name", read_only=True, default="")

    class Meta:
        model = Correction
        fields = ["field", "label", "before", "after", "reason", "made_by_name", "made_at"]
        read_only_fields = fields


class ContactSerializer(serializers.ModelSerializer):
    class Meta:
        model = Contact
        fields = ["full_name", "phone", "email"]
        read_only_fields = fields
