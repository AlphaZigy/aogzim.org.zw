"""
Reading and writing event configuration.

Two audiences, two sets of serializers, deliberately not shared.

The **public** ones answer "what is on, when, where and what does it cost" and
carry nothing else — no capacity, no internal contacts, no organiser notes.
Section 11.1 says authorisation is enforced on the server; the simplest way to
be sure a field never leaks is for it not to be in the serializer a public
endpoint uses.

The **organiser** ones are writable and validate the things that quietly break
registration later: a pricing period that overlaps another (so the price on a
given day is ambiguous), a window that closes before it opens, a category
removed after people have registered for it.
"""

from django.db import transaction
from rest_framework import serializers

from .models import (
    CategoryPrice,
    CustomField,
    CustomFieldOption,
    Event,
    EventCategory,
    PricingPeriod,
)


# ------------------------------------------------------------- categories ----


class EventCategorySerializer(serializers.ModelSerializer):
    registration_count = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = EventCategory
        fields = ["id", "name", "description", "order", "is_active", "registration_count"]

    def get_registration_count(self, category):
        return category.registrations.exclude(status="cancelled").count()

    def validate_name(self, value):
        """
        Unique per event, checked here so the answer is a field error rather
        than a 500 from the database constraint.
        """
        name = value.strip()
        event = self.context.get("event") or getattr(self.instance, "event", None)
        if event is None:
            return name

        clash = event.categories.filter(name__iexact=name)
        if self.instance:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise serializers.ValidationError(f"{event.name} already has a {name} category.")
        return name


# ---------------------------------------------------------------- pricing ----


class CategoryPriceSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)

    class Meta:
        model = CategoryPrice
        fields = ["id", "category", "category_name", "amount"]

    def validate_amount(self, value):
        if value < 0:
            raise serializers.ValidationError("A price cannot be negative.")
        return value


class PricingPeriodSerializer(serializers.ModelSerializer):
    prices = CategoryPriceSerializer(many=True, read_only=True)
    is_current = serializers.BooleanField(read_only=True)

    class Meta:
        model = PricingPeriod
        fields = ["id", "name", "starts_on", "ends_on", "order", "is_current", "prices"]

    def validate(self, data):
        event = self.context.get("event") or getattr(self.instance, "event", None)
        starts = data.get("starts_on") or getattr(self.instance, "starts_on", None)
        ends = data.get("ends_on") or getattr(self.instance, "ends_on", None)

        if starts and ends and ends < starts:
            raise serializers.ValidationError(
                {"ends_on": "A pricing period cannot end before it starts."}
            )

        if event and starts and ends:
            # Overlapping periods make the price on a given day ambiguous:
            # `Event.resolve_price` would pick whichever starts first and the
            # other would silently never apply. Better to refuse here than to
            # charge people from a period nobody meant to use.
            overlapping = event.pricing_periods.filter(
                starts_on__lte=ends, ends_on__gte=starts
            )
            if self.instance:
                overlapping = overlapping.exclude(pk=self.instance.pk)
            clash = overlapping.first()
            if clash:
                raise serializers.ValidationError(
                    {
                        "starts_on": (
                            f"These dates overlap the {clash.name} period "
                            f"({clash.starts_on:%d %b} to {clash.ends_on:%d %b %Y}). "
                            "Pricing periods must not overlap."
                        )
                    }
                )
        return data


class PriceGridSerializer(serializers.Serializer):
    """
    The whole price matrix for an event, set in one request.

    Prices are edited as a grid — categories down, periods across — and one
    request per cell would mean a half-saved grid whenever the connection
    drops mid-edit. This writes them together, inside a transaction.
    """

    prices = serializers.ListField(child=serializers.DictField(), allow_empty=True)

    def validate_prices(self, rows):
        event = self.context["event"]
        periods = {period.pk: period for period in event.pricing_periods.all()}
        categories = {category.pk: category for category in event.categories.all()}

        cleaned = []
        for index, row in enumerate(rows):
            try:
                period_id = int(row.get("period"))
                category_id = int(row.get("category"))
                amount = row.get("amount")
            except (TypeError, ValueError) as error:
                raise serializers.ValidationError(
                    f"Row {index + 1} is missing a period, a category or an amount."
                ) from error

            if period_id not in periods:
                raise serializers.ValidationError(
                    f"Row {index + 1} refers to a pricing period that is not on this event."
                )
            if category_id not in categories:
                raise serializers.ValidationError(
                    f"Row {index + 1} refers to a category that is not on this event."
                )

            try:
                amount = round(float(amount), 2)
            except (TypeError, ValueError) as error:
                raise serializers.ValidationError(
                    f"Row {index + 1} has an amount that is not a number."
                ) from error
            if amount < 0:
                raise serializers.ValidationError(f"Row {index + 1} has a negative amount.")

            cleaned.append((periods[period_id], categories[category_id], amount))
        return cleaned

    @transaction.atomic
    def save(self):
        """
        Applies the grid, and returns what changed.

        A cell left out of the request is deleted, so clearing a price is
        expressible. The change list is what the audit entry records — "set 6
        prices" says nothing useful; "Adult Early 20 -> 25" does.
        """
        event = self.context["event"]
        submitted = self.validated_data["prices"]

        existing = {
            (price.period_id, price.category_id): price
            for price in CategoryPrice.objects.filter(period__event=event)
        }
        changes = {}
        kept = set()

        for period, category, amount in submitted:
            key = (period.pk, category.pk)
            kept.add(key)
            price = existing.get(key)
            label = f"{category.name} / {period.name}"

            if price is None:
                CategoryPrice.objects.create(period=period, category=category, amount=amount)
                changes[label] = [None, amount]
            elif float(price.amount) != amount:
                changes[label] = [float(price.amount), amount]
                price.amount = amount
                price.save(update_fields=["amount"])

        for key, price in existing.items():
            if key not in kept:
                changes[f"{price.category.name} / {price.period.name}"] = [
                    float(price.amount),
                    None,
                ]
                price.delete()

        return changes


# ----------------------------------------------------------- custom fields ----


class CustomFieldOptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = CustomFieldOption
        fields = ["id", "value", "label", "order", "is_active"]


class CustomFieldSerializer(serializers.ModelSerializer):
    options = CustomFieldOptionSerializer(many=True, required=False)
    takes_options = serializers.BooleanField(read_only=True)

    class Meta:
        model = CustomField
        fields = [
            "id",
            "key",
            "label",
            "help_text",
            "kind",
            "required",
            "order",
            "is_active",
            "takes_options",
            "options",
        ]
        extra_kwargs = {"key": {"required": False}}

    def validate(self, data):
        kind = data.get("kind") or getattr(self.instance, "kind", CustomField.Kind.SHORT_TEXT)
        options = data.get("options")

        if kind in CustomField.CHOICE_KINDS and options is not None and not options:
            raise serializers.ValidationError(
                {"options": "A dropdown, radio or checkbox field needs at least one option."}
            )
        if kind not in CustomField.CHOICE_KINDS and options:
            raise serializers.ValidationError(
                {"options": f"A {kind.replace('_', ' ')} field does not take options."}
            )
        return data

    @transaction.atomic
    def create(self, validated_data):
        options = validated_data.pop("options", [])
        field = CustomField.objects.create(**validated_data)
        self._write_options(field, options)
        return field

    @transaction.atomic
    def update(self, instance, validated_data):
        options = validated_data.pop("options", None)
        for name, value in validated_data.items():
            setattr(instance, name, value)
        instance.save()
        if options is not None:
            self._write_options(instance, options)
        return instance

    @staticmethod
    def _write_options(field, options):
        """
        Replaces the option list, keeping the rows that already existed.

        Matching on `value` rather than deleting and re-creating matters:
        answers point at the field by key, but an option row deleted and
        remade would churn ids for no reason, and any future foreign key to
        an option would break.
        """
        existing = {option.value: option for option in field.options.all()}
        seen = set()

        for order, option in enumerate(options):
            value = (option.get("value") or "").strip()
            if not value:
                continue
            seen.add(value)
            row = existing.get(value)
            if row is None:
                CustomFieldOption.objects.create(
                    field=field,
                    value=value,
                    label=option.get("label") or value,
                    order=order,
                    is_active=option.get("is_active", True),
                )
            else:
                row.label = option.get("label") or value
                row.order = order
                row.is_active = option.get("is_active", True)
                row.save(update_fields=["label", "order", "is_active"])

        field.options.exclude(value__in=seen).delete()


# ----------------------------------------------------------------- events ----


class EventListSerializer(serializers.ModelSerializer):
    """The organiser list. Compact enough to render a hundred rows."""

    registration_state = serializers.SerializerMethodField()
    blocked_reason = serializers.SerializerMethodField()
    registration_count = serializers.IntegerField(
        source="confirmed_or_pending_count", read_only=True
    )
    ministry_name = serializers.CharField(source="ministry.name", read_only=True, default="")

    class Meta:
        model = Event
        fields = [
            "id",
            "code",
            "slug",
            "name",
            "venue",
            "starts_on",
            "ends_on",
            "is_active",
            "registration_open",
            "registration_state",
            "blocked_reason",
            "payment_required",
            "currency",
            "capacity",
            "registration_count",
            "ministry",
            "ministry_name",
        ]

    def get_blocked_reason(self, event):
        return event.registration_blocked_reason()

    def get_registration_state(self, event):
        if not event.is_active:
            return "archived"
        return "open" if event.accepts_registrations else "closed"


class EventSerializer(EventListSerializer):
    """The organiser detail view, and the write shape for create and edit."""

    categories = EventCategorySerializer(many=True, read_only=True)
    pricing_periods = PricingPeriodSerializer(many=True, read_only=True)
    custom_fields = CustomFieldSerializer(many=True, read_only=True)
    current_period = serializers.SerializerMethodField()
    created_by_name = serializers.CharField(
        source="created_by.full_name", read_only=True, default=""
    )

    class Meta(EventListSerializer.Meta):
        fields = EventListSerializer.Meta.fields + [
            "description",
            "banner_image",
            "department",
            "contact_name",
            "contact_phone",
            "contact_email",
            "registration_opens_at",
            "registration_closes_at",
            "ignore_registration_window",
            "categories",
            "pricing_periods",
            "custom_fields",
            "current_period",
            "created_by_name",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["slug", "created_at", "updated_at"]
        # DRF adds a UniqueValidator from the model's unique=True, and it runs
        # before `validate_code` — so the caller would get "event with this
        # code already exists" instead of the explanation below. Clearing it
        # hands the check to `validate_code`, which also normalises the case.
        extra_kwargs = {"code": {"validators": []}}

    def get_current_period(self, event):
        period = event.period_for()
        return period.name if period else None

    def validate_code(self, value):
        code = (value or "").strip().upper()
        if not code:
            raise serializers.ValidationError("An event needs a short code.")
        clash = Event.objects.filter(code=code)
        if self.instance:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise serializers.ValidationError(
                f"{code} is already used by another event. Codes appear on every "
                "registration reference, so they have to be unique."
            )
        return code

    def validate(self, data):
        starts = data.get("starts_on", getattr(self.instance, "starts_on", None))
        ends = data.get("ends_on", getattr(self.instance, "ends_on", None))
        if starts and ends and ends < starts:
            raise serializers.ValidationError(
                {"ends_on": "An event cannot end before it starts."}
            )

        opens = data.get("registration_opens_at", getattr(self.instance, "registration_opens_at", None))
        closes = data.get("registration_closes_at", getattr(self.instance, "registration_closes_at", None))
        if opens and closes and closes < opens:
            raise serializers.ValidationError(
                {"registration_closes_at": "Registration cannot close before it opens."}
            )

        capacity = data.get("capacity", getattr(self.instance, "capacity", None))
        if capacity is not None and self.instance:
            taken = self.instance.confirmed_or_pending_count
            if capacity < taken:
                raise serializers.ValidationError(
                    {
                        "capacity": (
                            f"{taken} people are already registered. Set the capacity "
                            "to at least that, or cancel registrations first."
                        )
                    }
                )
        return data


# ----------------------------------------------------------------- public ----


class PublicCategorySerializer(serializers.ModelSerializer):
    """A category with what it costs today, which is the only price that matters."""

    price = serializers.SerializerMethodField()

    class Meta:
        model = EventCategory
        fields = ["id", "name", "description", "price"]

    def get_price(self, category):
        event = self.context["event"]
        if not event.payment_required:
            return None
        price = self.context["prices"].get(category.pk)
        return str(price) if price is not None else None


class PublicEventSerializer(serializers.ModelSerializer):
    """
    What a member browsing the site may see.

    Capacity, internal contacts, the organiser who created it and the pricing
    history are all absent by construction.
    """

    open_for_registration = serializers.SerializerMethodField()
    closed_reason = serializers.SerializerMethodField()
    price_from = serializers.SerializerMethodField()
    online_payment_available = serializers.SerializerMethodField()
    ministry_name = serializers.CharField(source="ministry.name", read_only=True, default="")

    class Meta:
        model = Event
        fields = [
            "slug",
            "code",
            "name",
            "description",
            "venue",
            "starts_on",
            "ends_on",
            "banner_image",
            "department",
            "ministry_name",
            "payment_required",
            "currency",
            "open_for_registration",
            "closed_reason",
            "price_from",
            "online_payment_available",
        ]

    def get_open_for_registration(self, event):
        return event.accepts_registrations

    def get_closed_reason(self, event):
        return event.registration_blocked_reason()

    def get_online_payment_available(self, event):
        """
        Whether to offer paying online at all.

        The event charging and the gateway being configured are two different
        things, and until both are true the interface must not show a "Pay
        now" button. A button that always answers "payment is not set up" is
        worse than no button: it is the point at which someone stops trusting
        the rest of the page.
        """
        from payments import paynow

        return bool(event.payment_required and paynow.is_configured())

    def get_price_from(self, event):
        """The cheapest category today — "from $10" on a card."""
        if not event.payment_required:
            return None
        period = event.period_for()
        if period is None:
            return None
        cheapest = period.prices.order_by("amount").values_list("amount", flat=True).first()
        return str(cheapest) if cheapest is not None else None


class PublicFieldSerializer(serializers.ModelSerializer):
    """
    One administrator-defined question, as the registration form renders it.

    Section 7.4: the form is composed at runtime from core fields plus this
    list, so one React component renders an eight-field event and a
    thirteen-field one. Retired questions are filtered out by the view, not
    here — the answers already collected keep their own copy of the label.
    """

    options = serializers.SerializerMethodField()

    class Meta:
        model = CustomField
        fields = ["key", "label", "help_text", "kind", "required", "options"]

    def get_options(self, field):
        if not field.takes_options:
            return []
        return [
            {"value": option.value, "label": option.label}
            for option in field.options.all()
            if option.is_active
        ]


class PublicEventDetailSerializer(PublicEventSerializer):
    categories = serializers.SerializerMethodField()
    custom_fields = serializers.SerializerMethodField()
    current_period = serializers.SerializerMethodField()
    contact_phone = serializers.CharField(read_only=True)
    contact_email = serializers.EmailField(read_only=True)

    class Meta(PublicEventSerializer.Meta):
        fields = PublicEventSerializer.Meta.fields + [
            "categories",
            "custom_fields",
            "current_period",
            "contact_phone",
            "contact_email",
            "programme_published",
            "ecocash",
        ]

    ecocash = serializers.SerializerMethodField()

    def get_ecocash(self, event):
        """
        Where to send EcoCash for this event, today. Members are told the
        number and the name EcoCash will show them, so they can see they are
        paying the church and not somebody using its name.
        """
        if not event.payment_required:
            return None
        from payments.models import ReceivingNumber

        number = ReceivingNumber.in_force(event)
        if number is None:
            return None
        return {"number": number.number, "account_name": number.account_name}

    def get_custom_fields(self, event):
        questions = [field for field in event.custom_fields.all() if field.is_active]
        questions.sort(key=lambda field: (field.order, field.pk))
        return PublicFieldSerializer(questions, many=True).data

    def get_current_period(self, event):
        period = event.period_for()
        return period.name if period else None

    def get_categories(self, event):
        period = event.period_for()
        prices = (
            dict(period.prices.values_list("category_id", "amount")) if period else {}
        )
        return PublicCategorySerializer(
            event.categories.filter(is_active=True),
            many=True,
            context={"event": event, "prices": prices},
        ).data
