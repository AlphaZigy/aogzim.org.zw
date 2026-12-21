"""
The storeroom's rules.

Stock moves only through `move`, which holds the item's row while it checks
what is on the shelf, so two people issuing the last bag of rice at once
cannot both succeed.
"""

from decimal import Decimal

from django.db import IntegrityError, transaction
from django.utils import timezone

from finance.services import Refused

from .models import StockMovement, StoreItem


def find_or_add_item(*, event, name, unit, category=StoreItem.Category.GROCERIES, **extra):
    """The same rice in the same unit is one item, however it was typed."""
    name, unit = name.strip(), unit.strip()
    if not name or not unit:
        raise Refused("Give the item a name and a unit.", "item")
    existing = StoreItem.objects.filter(event=event, name__iexact=name, unit__iexact=unit).first()
    if existing:
        return existing, False
    try:
        with transaction.atomic():
            return StoreItem.objects.create(event=event, name=name, unit=unit, category=category, **extra), True
    except IntegrityError:
        return StoreItem.objects.get(event=event, name__iexact=name, unit__iexact=unit), False


def move(*, item, kind, quantity, user, party="", note="", donation=None, budget_line=None,
         meal=None, client_id=None):
    if client_id:
        existing = StockMovement.objects.filter(client_id=client_id).first()
        if existing:
            if existing.item_id != item.pk:
                raise Refused("That submission belongs to another item.", "client_id")
            return existing, False

    quantity = Decimal(str(quantity))
    if quantity <= 0:
        raise Refused("The quantity must be more than zero.", "quantity")
    if kind == StockMovement.Kind.WRITTEN_OFF and not note.strip():
        raise Refused("Say why it is written off — spoilt, lost, miscounted.", "reason")
    for linked, label in ((donation, "donation"), (budget_line, "budget line"), (meal, "meal")):
        if linked is not None and linked.event_id != item.event_id:
            raise Refused(f"That {label} belongs to another event.", "event")

    try:
        with transaction.atomic():
            item = StoreItem.objects.select_for_update().get(pk=item.pk)
            if kind != StockMovement.Kind.RECEIVED:
                on_hand = item.on_hand()
                if quantity > on_hand:
                    raise Refused(
                        f"Only {on_hand:g} {item.unit} of {item.name} is in the store.",
                        "short",
                    )
            movement = StockMovement.objects.create(
                item=item,
                kind=kind,
                quantity=quantity,
                party=party.strip()[:150],
                note=note.strip()[:300],
                donation=donation,
                budget_line=budget_line,
                meal=meal,
                recorded_by=user,
                **({"client_id": client_id} if client_id else {}),
            )
    except IntegrityError:
        if client_id and StockMovement.objects.filter(client_id=client_id).exists():
            return StockMovement.objects.get(client_id=client_id), False
        raise
    return movement, True


def receive_donation(*, donation, user, quantity, item=None, name="", unit="", category=None):
    """
    Takes donated goods into the store, once. The movement points back at the
    donation, so the receipt in the books and the stock on the shelf agree.
    """
    from finance.models import Donation

    if donation.kind != Donation.Kind.GOODS:
        raise Refused("Only donated goods go into the store.", "kind")
    if donation.is_void:
        raise Refused("That donation is void.", "void")
    if donation.stock_movements.filter(voided_at__isnull=True).exists():
        raise Refused("Those goods are already in the store.", "received")
    if item is None:
        item, _ = find_or_add_item(
            event=donation.event,
            name=name,
            unit=unit,
            **({"category": category} if category else {}),
        )
    return move(
        item=item,
        kind=StockMovement.Kind.RECEIVED,
        quantity=quantity,
        user=user,
        party=donation.donor_name,
        note=f"Donation {donation.receipt_no}",
        donation=donation,
    )


def void_movement(movement, user, reason):
    reason = (reason or "").strip()
    if not reason:
        raise Refused("Say why it is being voided.", "reason")
    with transaction.atomic():
        item = StoreItem.objects.select_for_update().get(pk=movement.item_id)
        movement = StockMovement.objects.select_for_update().get(pk=movement.pk)
        if movement.is_void:
            raise Refused("That entry is already void.", "void")
        if movement.kind == StockMovement.Kind.RECEIVED and item.on_hand() - movement.quantity < 0:
            raise Refused(
                "Some of that delivery has already been issued. Void those issues first, "
                "or record a write-off instead.",
                "issued",
            )
        movement.voided_at = timezone.now()
        movement.voided_by = user
        movement.void_reason = reason[:300]
        movement.save(update_fields=["voided_at", "voided_by", "void_reason"])
    return movement
