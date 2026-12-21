"""
Storeroom, equipment and meals over HTTP.

    GET   logistics/meta/                       logistics.view
    GET   logistics/store/                      logistics.view
    POST  logistics/store/                      logistics.manage
    PATCH logistics/store/<pk>/                 logistics.manage
    GET   logistics/store/<pk>/movements/       logistics.view
    POST  logistics/store/<pk>/movements/       logistics.manage
    POST  logistics/movements/<pk>/void/        logistics.manage
    GET   logistics/donated-goods/              logistics.view
    POST  logistics/donated-goods/<pk>/receive/ logistics.manage
    GET   logistics/equipment/                  logistics.view
    POST  logistics/equipment/                  logistics.manage
    PATCH logistics/equipment/<pk>/             logistics.manage
    GET   logistics/meals/                      logistics.view
    POST  logistics/meals/                      logistics.manage
    PATCH logistics/meals/<pk>/                 logistics.manage
    DELETE logistics/meals/<pk>/                logistics.manage
"""

from django.db import IntegrityError, transaction
from django.db.models import DecimalField, Q, Sum, Value
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.response import Response

from accounts.api import EventPermission, method_permissions
from audit.record import record
from events.views import EventScopedView
from finance.models import BudgetLine, Donation
from finance.services import Refused
from registrations.models import Registration

from . import services
from .models import Equipment, Meal, StockMovement, StoreItem

QTY = {"max_digits": 10, "decimal_places": 2}


def refused(error):
    return Response({"detail": error.message, "code": error.code}, status=status.HTTP_400_BAD_REQUEST)


def name(user):
    return user.get_full_name() if user else ""


def stamp(value):
    return value.isoformat() if value else None


def qty(value):
    return f"{value:.2f}".rstrip("0").rstrip(".") if value is not None else None


def pairs(choices):
    return [{"value": value, "label": label} for value, label in choices]


def changed(instance, data, fields):
    """Applies `data` and returns {field: [before, after]} for what moved."""
    changes = {}
    for field in fields:
        if field in data and getattr(instance, field) != data[field]:
            changes[field] = [str(getattr(instance, field)), str(data[field])]
            setattr(instance, field, data[field])
    return changes


class Meta(EventScopedView):
    permission_classes = [EventPermission]
    required_permission = "logistics.view"

    def get(self, request, event_id):
        event = self.get_event()
        groups = sorted(set(Meal.objects.filter(event=event).values_list("group", flat=True)))
        return Response(
            {
                "store_categories": pairs(StoreItem.Category.choices),
                "movement_kinds": pairs(StockMovement.Kind.choices),
                "equipment_categories": pairs(Equipment.Category.choices),
                "equipment_sources": pairs(Equipment.Source.choices),
                "equipment_statuses": pairs(Equipment.Status.choices),
                "sittings": pairs(Meal.Sitting.choices),
                "meal_groups": groups or ["Everyone"],
                "units": ["kg", "litres", "bags", "crates", "cartons", "cases", "dozens", "loaves", "packets", "each"],
                # What the kitchen caters for unless told otherwise.
                "confirmed_people": Registration.objects.filter(
                    event=event, status=Registration.Status.CONFIRMED
                ).count(),
                "starts_on": stamp(event.starts_on),
                "ends_on": stamp(event.ends_on),
            }
        )


# ------------------------------------------------------------------ storeroom --


def stocked(queryset):
    live = Q(movements__voided_at__isnull=True)
    received = Q(movements__kind=StockMovement.Kind.RECEIVED)
    decimal = DecimalField(max_digits=12, decimal_places=2)
    return queryset.annotate(
        received=Coalesce(Sum("movements__quantity", filter=live & received), Value(0), output_field=decimal),
        out=Coalesce(Sum("movements__quantity", filter=live & ~received), Value(0), output_field=decimal),
    )


def item_out(item):
    on_hand = item.received - item.out if hasattr(item, "received") else item.on_hand()
    return {
        "id": item.pk,
        "name": item.name,
        "category": item.category,
        "category_label": item.get_category_display(),
        "unit": item.unit,
        "on_hand": qty(on_hand),
        "received": qty(getattr(item, "received", None)),
        "issued": qty(getattr(item, "out", None)),
        "reorder_level": qty(item.reorder_level),
        "low": item.reorder_level is not None and on_hand <= item.reorder_level,
        "notes": item.notes,
    }


def movement_out(movement):
    return {
        "id": movement.pk,
        "item": movement.item_id,
        "kind": movement.kind,
        "kind_label": movement.get_kind_display(),
        "quantity": qty(movement.quantity),
        "party": movement.party,
        "note": movement.note,
        "donation": movement.donation.receipt_no if movement.donation_id else None,
        "budget_line": movement.budget_line.description if movement.budget_line_id else None,
        "meal": str(movement.meal) if movement.meal_id else None,
        "recorded_by": name(movement.recorded_by),
        "recorded_at": stamp(movement.recorded_at),
        "voided": movement.is_void,
        "voided_by": name(movement.voided_by),
        "void_reason": movement.void_reason,
    }


class ItemInput(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    unit = serializers.CharField(max_length=20)
    category = serializers.ChoiceField(choices=StoreItem.Category.choices, default=StoreItem.Category.GROCERIES)
    reorder_level = serializers.DecimalField(min_value=0, required=False, allow_null=True, **QTY)
    notes = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


class Store(EventScopedView):
    permission_classes = [method_permissions(GET="logistics.view", POST="logistics.manage")]

    def get(self, request, event_id):
        items = stocked(StoreItem.objects.filter(event=self.get_event()))
        return Response([item_out(item) for item in items])

    def post(self, request, event_id):
        event = self.get_event()
        data = ItemInput(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            item, created = services.find_or_add_item(event=event, **data.validated_data)
        except Refused as error:
            return refused(error)
        if created:
            record(
                "logistics.item",
                f"{name(request.user)} added {item} to the storeroom at {event.name}.",
                request=request,
                event=event,
                target=item,
            )
        return Response(
            item_out(stocked(StoreItem.objects.filter(pk=item.pk)).get()),
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class StoreItemDetail(EventScopedView):
    permission_classes = [method_permissions(PATCH="logistics.manage")]

    def patch(self, request, event_id, pk):
        event = self.get_event()
        item = get_object_or_404(StoreItem, pk=pk, event=event)
        data = ItemInput(data=request.data, partial=True)
        data.is_valid(raise_exception=True)
        values = data.validated_data
        if "unit" in values and values["unit"] != item.unit and item.movements.exists():
            # Changing kg to bags would silently change what every past
            # movement meant.
            return refused(Refused("Stock has moved in this unit; add a new item for a different unit.", "unit"))
        changes = changed(item, values, ["name", "unit", "category", "reorder_level", "notes"])
        if changes:
            item.save()
            record(
                "logistics.item.update",
                f"{name(request.user)} changed storeroom item {item}.",
                request=request,
                event=event,
                target=item,
                changes=changes,
            )
        return Response(item_out(stocked(StoreItem.objects.filter(pk=item.pk)).get()))


class MovementInput(serializers.Serializer):
    kind = serializers.ChoiceField(choices=StockMovement.Kind.choices)
    quantity = serializers.DecimalField(min_value=0, **QTY)
    party = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    note = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")
    budget_line = serializers.IntegerField(required=False, allow_null=True)
    meal = serializers.IntegerField(required=False, allow_null=True)
    client_id = serializers.UUIDField(required=False, allow_null=True)


def movements():
    return StockMovement.objects.select_related(
        "item", "donation", "budget_line", "meal", "recorded_by", "voided_by"
    )


class Movements(EventScopedView):
    permission_classes = [method_permissions(GET="logistics.view", POST="logistics.manage")]

    def get(self, request, event_id, pk):
        item = get_object_or_404(StoreItem, pk=pk, event=self.get_event())
        return Response([movement_out(m) for m in movements().filter(item=item)[:200]])

    def post(self, request, event_id, pk):
        event = self.get_event()
        item = get_object_or_404(StoreItem, pk=pk, event=event)
        data = MovementInput(data=request.data)
        data.is_valid(raise_exception=True)
        values = dict(data.validated_data)
        line_id, meal_id = values.pop("budget_line", None), values.pop("meal", None)
        try:
            movement, created = services.move(
                item=item,
                user=request.user,
                budget_line=get_object_or_404(BudgetLine, pk=line_id, event=event) if line_id else None,
                meal=get_object_or_404(Meal, pk=meal_id, event=event) if meal_id else None,
                **values,
            )
        except Refused as error:
            return refused(error)
        if created:
            record(
                f"logistics.stock.{movement.kind}",
                f"{name(request.user)}: {movement}"
                + (f" ({movement.party})" if movement.party else "")
                + f" at {event.name}.",
                request=request,
                event=event,
                target=movement,
            )
        return Response(
            {
                "movement": movement_out(movements().get(pk=movement.pk)),
                "item": item_out(stocked(StoreItem.objects.filter(pk=item.pk)).get()),
            },
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class MovementVoid(EventScopedView):
    permission_classes = [EventPermission]
    required_permission = "logistics.manage"

    def post(self, request, event_id, pk):
        event = self.get_event()
        movement = get_object_or_404(StockMovement, pk=pk, item__event=event)
        try:
            movement = services.void_movement(movement, request.user, request.data.get("reason", ""))
        except Refused as error:
            return refused(error)
        record(
            "logistics.stock.void",
            f"{name(request.user)} voided {movement}: {movement.void_reason}",
            request=request,
            event=event,
            target=movement,
        )
        return Response(movement_out(movements().get(pk=movement.pk)))


class DonatedGoods(EventScopedView):
    """Goods given for the event that have not yet been taken into the store."""

    permission_classes = [EventPermission]
    required_permission = "logistics.view"

    def get(self, request, event_id):
        event = self.get_event()
        received = StockMovement.objects.filter(
            donation__event=event, voided_at__isnull=True
        ).values("donation_id")
        waiting = (
            Donation.objects.live()
            .filter(event=event, kind=Donation.Kind.GOODS)
            .exclude(pk__in=received)
            .order_by("recorded_at")
        )
        return Response(
            [
                {
                    "id": d.pk,
                    "receipt_no": d.receipt_no,
                    "donor_name": d.donor_name,
                    "description": d.description,
                    "instructions": d.instructions,
                    "recorded_at": stamp(d.recorded_at),
                }
                for d in waiting
            ]
        )


class ReceiveInput(serializers.Serializer):
    quantity = serializers.DecimalField(min_value=0, **QTY)
    item = serializers.IntegerField(required=False, allow_null=True)
    name = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    unit = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    category = serializers.ChoiceField(choices=StoreItem.Category.choices, required=False)


class ReceiveDonation(EventScopedView):
    permission_classes = [EventPermission]
    required_permission = "logistics.manage"

    def post(self, request, event_id, pk):
        event = self.get_event()
        donation = get_object_or_404(Donation, pk=pk, event=event)
        data = ReceiveInput(data=request.data)
        data.is_valid(raise_exception=True)
        values = dict(data.validated_data)
        item_id = values.pop("item", None)
        try:
            movement, _ = services.receive_donation(
                donation=donation,
                user=request.user,
                item=get_object_or_404(StoreItem, pk=item_id, event=event) if item_id else None,
                **values,
            )
        except Refused as error:
            return refused(error)
        record(
            "logistics.stock.received",
            f"{name(request.user)} took donation {donation.receipt_no} into the store: {movement}.",
            request=request,
            event=event,
            target=movement,
        )
        return Response(
            {
                "movement": movement_out(movements().get(pk=movement.pk)),
                "item": item_out(stocked(StoreItem.objects.filter(pk=movement.item_id)).get()),
            },
            status=status.HTTP_201_CREATED,
        )


# ------------------------------------------------------------------ equipment --


def equipment_out(row):
    return {
        "id": row.pk,
        "name": row.name,
        "category": row.category,
        "category_label": row.get_category_display(),
        "quantity": row.quantity,
        "source": row.source,
        "source_label": row.get_source_display(),
        "supplier": row.supplier,
        "contact": row.contact,
        "responsible": row.responsible,
        "status": row.status,
        "status_label": row.get_status_display(),
        "needed_from": stamp(row.needed_from),
        "needed_until": stamp(row.needed_until),
        "budget_line": row.budget_line_id,
        "budget_line_label": (
            f"{row.budget_line.description} — {row.budget_line.tender} {row.budget_line.amount} "
            f"({row.budget_line.get_status_display().lower()})"
            if row.budget_line_id
            else ""
        ),
        "notes": row.notes,
        "updated_at": stamp(row.updated_at),
    }


class EquipmentInput(serializers.Serializer):
    name = serializers.CharField(max_length=150)
    category = serializers.ChoiceField(choices=Equipment.Category.choices, default=Equipment.Category.OTHER)
    quantity = serializers.IntegerField(min_value=1, default=1)
    source = serializers.ChoiceField(choices=Equipment.Source.choices, default=Equipment.Source.HIRED)
    supplier = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    contact = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    responsible = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    status = serializers.ChoiceField(choices=Equipment.Status.choices, default=Equipment.Status.NEEDED)
    needed_from = serializers.DateField(required=False, allow_null=True)
    needed_until = serializers.DateField(required=False, allow_null=True)
    budget_line = serializers.IntegerField(required=False, allow_null=True)
    notes = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


EQUIPMENT_FIELDS = [
    "name", "category", "quantity", "source", "supplier", "contact", "responsible",
    "status", "needed_from", "needed_until", "budget_line", "notes",
]


def resolve_line(event, values):
    if "budget_line" in values:
        line_id = values["budget_line"]
        values["budget_line"] = (
            get_object_or_404(BudgetLine, pk=line_id, event=event) if line_id else None
        )
    return values


class EquipmentList(EventScopedView):
    permission_classes = [method_permissions(GET="logistics.view", POST="logistics.manage")]

    def get(self, request, event_id):
        rows = Equipment.objects.filter(event=self.get_event()).select_related("budget_line")
        return Response([equipment_out(row) for row in rows])

    def post(self, request, event_id):
        event = self.get_event()
        data = EquipmentInput(data=request.data)
        data.is_valid(raise_exception=True)
        row = Equipment.objects.create(
            event=event, created_by=request.user, **resolve_line(event, dict(data.validated_data))
        )
        record(
            "logistics.equipment",
            f"{name(request.user)} added {row} ({row.get_status_display().lower()}) at {event.name}.",
            request=request,
            event=event,
            target=row,
        )
        return Response(equipment_out(row), status=status.HTTP_201_CREATED)


class EquipmentDetail(EventScopedView):
    permission_classes = [method_permissions(PATCH="logistics.manage")]

    def patch(self, request, event_id, pk):
        event = self.get_event()
        row = get_object_or_404(Equipment, pk=pk, event=event)
        data = EquipmentInput(data=request.data, partial=True)
        data.is_valid(raise_exception=True)
        changes = changed(row, resolve_line(event, dict(data.validated_data)), EQUIPMENT_FIELDS)
        if changes:
            row.save()
            summary = (
                f"{name(request.user)} marked {row} {row.get_status_display().lower()}."
                if list(changes) == ["status"]
                else f"{name(request.user)} changed {row}."
            )
            record("logistics.equipment.update", summary, request=request, event=event, target=row, changes=changes)
        return Response(equipment_out(Equipment.objects.select_related("budget_line").get(pk=row.pk)))


# ---------------------------------------------------------------------- meals --


def meal_out(meal):
    return {
        "id": meal.pk,
        "day": stamp(meal.day),
        "sitting": meal.sitting,
        "sitting_label": meal.get_sitting_display(),
        "group": meal.group,
        "menu": meal.menu,
        "servings": meal.servings,
        "notes": meal.notes,
        "updated_by": name(meal.updated_by),
        "updated_at": stamp(meal.updated_at),
    }


class MealInput(serializers.Serializer):
    day = serializers.DateField()
    sitting = serializers.ChoiceField(choices=Meal.Sitting.choices)
    group = serializers.CharField(max_length=80, default="Everyone")
    menu = serializers.CharField(max_length=300)
    servings = serializers.IntegerField(min_value=0, default=0)
    notes = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


class Meals(EventScopedView):
    permission_classes = [method_permissions(GET="logistics.view", POST="logistics.manage")]

    def get(self, request, event_id):
        rows = Meal.objects.filter(event=self.get_event()).select_related("updated_by")
        return Response([meal_out(m) for m in rows])

    def post(self, request, event_id):
        """Sets the menu for one meal and group, replacing what was there."""
        event = self.get_event()
        data = MealInput(data=request.data)
        data.is_valid(raise_exception=True)
        values = dict(data.validated_data)
        values["group"] = values["group"].strip() or "Everyone"
        meal, created = Meal.objects.update_or_create(
            event=event,
            day=values.pop("day"),
            sitting=values.pop("sitting"),
            group=values.pop("group"),
            defaults={**values, "updated_by": request.user},
        )
        record(
            "logistics.meal",
            f"{name(request.user)} set {meal}: {meal.menu} for {meal.servings}.",
            request=request,
            event=event,
            target=meal,
        )
        return Response(meal_out(meal), status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class MealDetail(EventScopedView):
    permission_classes = [method_permissions(PATCH="logistics.manage", DELETE="logistics.manage")]

    def patch(self, request, event_id, pk):
        event = self.get_event()
        meal = get_object_or_404(Meal, pk=pk, event=event)
        data = MealInput(data=request.data, partial=True)
        data.is_valid(raise_exception=True)
        changes = changed(meal, data.validated_data, ["day", "sitting", "group", "menu", "servings", "notes"])
        if changes:
            meal.updated_by = request.user
            try:
                with transaction.atomic():
                    meal.save()
            except IntegrityError:
                return refused(Refused("That meal already has a menu for that group. Change that one instead.", "duplicate"))
            record("logistics.meal", f"{name(request.user)} changed {meal}.", request=request, event=event, target=meal, changes=changes)
        return Response(meal_out(meal))

    def delete(self, request, event_id, pk):
        event = self.get_event()
        meal = get_object_or_404(Meal, pk=pk, event=event)
        record("logistics.meal.remove", f"{name(request.user)} removed {meal} ({meal.menu}).", request=request, event=event, target=meal)
        meal.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
