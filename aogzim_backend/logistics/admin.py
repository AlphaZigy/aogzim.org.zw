"""
Changes belong in the portal, where they are checked. Editable here for
repairs; every edit is audited with a reason (config/admin_audit.py).
"""

from django.contrib import admin

from .models import Equipment, Meal, StockMovement, StoreItem


@admin.register(StoreItem)
class StoreItemAdmin(admin.ModelAdmin):
    list_display = ("name", "unit", "category", "event")
    list_filter = ("event", "category")


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    list_display = ("item", "kind", "quantity", "party", "recorded_by", "recorded_at", "voided_at")
    list_filter = ("kind", "item__event")


@admin.register(Equipment)
class EquipmentAdmin(admin.ModelAdmin):
    list_display = ("name", "quantity", "category", "source", "status", "event")
    list_filter = ("event", "category", "status")


@admin.register(Meal)
class MealAdmin(admin.ModelAdmin):
    list_display = ("day", "sitting", "group", "menu", "servings", "event")
    list_filter = ("event", "sitting")
