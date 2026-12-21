"""
Running the event on the ground: the storeroom, the equipment and the meals.

**Storeroom.** Stock is never typed in as a number. It is the sum of what
was received, less what was issued or written off — each a `StockMovement`
with who and when. A count that disagrees with the shelf is corrected by an
adjustment that says why, so the gap is on the record instead of quietly
overwritten. Nothing can be issued that the movements say is not there.

**Equipment.** Sound, stage, tents, chairs, power: what is needed, where it
comes from, and how far it has got — requested, confirmed, delivered,
returned. Its cost is not kept here. Anything bought or hired is a budget
line in the books, and an item may point at it, so money is counted once.

**Meals.** For each day and meal, what each group eats and how many to cater
for. The kitchen works from this; the storeroom issues against it.
"""

import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q, Sum


# ------------------------------------------------------------------ storeroom --


class StoreItem(models.Model):
    class Category(models.TextChoices):
        STARCHES = "starches", "Starches"
        PROTEIN = "protein", "Protein"
        VEGETABLES = "vegetables", "Vegetables and fruit"
        GROCERIES = "groceries", "Groceries"
        DRINKS = "drinks", "Drinks"
        CLEANING = "cleaning", "Cleaning and hygiene"
        KITCHEN = "kitchen", "Kitchen supplies"
        OTHER = "other", "Other"

    event = models.ForeignKey("events.Event", on_delete=models.PROTECT, related_name="store_items")
    name = models.CharField(max_length=120)
    category = models.CharField(max_length=12, choices=Category, default=Category.GROCERIES)
    unit = models.CharField(max_length=20, help_text="kg, litres, bags, crates, loaves…")
    reorder_level = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Warn when stock falls to this.",
    )
    notes = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["category", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["event", "name", "unit"], name="one_store_item_per_name_and_unit"
            ),
        ]

    def __str__(self):
        return f"{self.name} ({self.unit})"

    def on_hand(self):
        totals = self.movements.filter(voided_at__isnull=True).aggregate(
            received=Sum("quantity", filter=Q(kind=StockMovement.Kind.RECEIVED)),
            out=Sum("quantity", filter=~Q(kind=StockMovement.Kind.RECEIVED)),
        )
        return (totals["received"] or 0) - (totals["out"] or 0)


class StockMovement(models.Model):
    class Kind(models.TextChoices):
        RECEIVED = "received", "Received"
        ISSUED = "issued", "Issued"
        WRITTEN_OFF = "written_off", "Written off"

    item = models.ForeignKey(StoreItem, on_delete=models.PROTECT, related_name="movements")
    kind = models.CharField(max_length=12, choices=Kind)
    # Always positive; the kind says which way it went.
    quantity = models.DecimalField(max_digits=10, decimal_places=2)
    # Where it came from (received) or went to (issued), and why (written off).
    party = models.CharField(max_length=150, blank=True)
    note = models.CharField(max_length=300, blank=True)
    # Received goods that were given, or bought on a budget line. Optional
    # links, so the storeroom and the books tell the same story.
    donation = models.ForeignKey(
        "finance.Donation",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="stock_movements",
    )
    budget_line = models.ForeignKey(
        "finance.BudgetLine",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="stock_movements",
    )
    meal = models.ForeignKey(
        "logistics.Meal", on_delete=models.SET_NULL, null=True, blank=True, related_name="issues"
    )

    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    recorded_at = models.DateTimeField(auto_now_add=True)
    client_id = models.UUIDField(unique=True, default=uuid.uuid4)

    voided_at = models.DateTimeField(null=True, blank=True)
    voided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    void_reason = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["-recorded_at"]
        constraints = [
            models.CheckConstraint(condition=Q(quantity__gt=0), name="movement_quantity_positive"),
        ]

    def __str__(self):
        return f"{self.get_kind_display()} {self.quantity} {self.item.unit} {self.item.name}"

    @property
    def is_void(self):
        return self.voided_at is not None


# ------------------------------------------------------------------ equipment --


class Equipment(models.Model):
    class Category(models.TextChoices):
        SOUND = "sound", "Sound (PA)"
        STAGE = "stage", "Stage and lighting"
        TENTS = "tents", "Tents and shelter"
        SEATING = "seating", "Chairs and tables"
        POWER = "power", "Power and generators"
        WATER = "water", "Water and sanitation"
        TRANSPORT = "transport", "Vehicles"
        OTHER = "other", "Other"

    class Source(models.TextChoices):
        OWNED = "owned", "Church-owned"
        HIRED = "hired", "Hired"
        BORROWED = "borrowed", "Borrowed"
        DONATED = "donated", "Donated"

    class Status(models.TextChoices):
        NEEDED = "needed", "Needed"
        CONFIRMED = "confirmed", "Confirmed"
        DELIVERED = "delivered", "Delivered"
        RETURNED = "returned", "Returned"
        CANCELLED = "cancelled", "Cancelled"

    event = models.ForeignKey("events.Event", on_delete=models.PROTECT, related_name="equipment")
    name = models.CharField(max_length=150)
    category = models.CharField(max_length=12, choices=Category, default=Category.OTHER)
    quantity = models.PositiveIntegerField(default=1)
    source = models.CharField(max_length=10, choices=Source, default=Source.HIRED)
    supplier = models.CharField(max_length=150, blank=True, help_text="Who provides it.")
    contact = models.CharField(max_length=100, blank=True, help_text="Their phone or name to call.")
    responsible = models.CharField(
        max_length=150, blank=True, help_text="Who on the team sees it arrive and go back."
    )
    status = models.CharField(max_length=10, choices=Status, default=Status.NEEDED, db_index=True)
    needed_from = models.DateField(null=True, blank=True)
    needed_until = models.DateField(null=True, blank=True)
    budget_line = models.ForeignKey(
        "finance.BudgetLine",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="equipment",
    )
    notes = models.CharField(max_length=300, blank=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["category", "name"]
        verbose_name_plural = "equipment"

    def __str__(self):
        return f"{self.quantity} × {self.name}"


# ---------------------------------------------------------------------- meals --


class Meal(models.Model):
    class Sitting(models.TextChoices):
        BREAKFAST = "breakfast", "Breakfast"
        LUNCH = "lunch", "Lunch"
        SUPPER = "supper", "Supper"
        TEA = "tea", "Tea"

    event = models.ForeignKey("events.Event", on_delete=models.PROTECT, related_name="meals")
    day = models.DateField()
    sitting = models.CharField(max_length=10, choices=Sitting)
    group = models.CharField(
        max_length=80,
        default="Everyone",
        help_text="Who it is for: everyone, speakers and guests, kitchen staff, children…",
    )
    menu = models.CharField(max_length=300)
    servings = models.PositiveIntegerField(default=0, help_text="How many to cater for.")
    notes = models.CharField(max_length=300, blank=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["day", "sitting", "group"]
        constraints = [
            models.UniqueConstraint(
                fields=["event", "day", "sitting", "group"], name="one_menu_per_meal_and_group"
            ),
        ]

    def __str__(self):
        return f"{self.get_sitting_display()} {self.day} — {self.group}"
