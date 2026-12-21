"""Read-only: changes go through the portal, where they are checked and audited."""

from django.contrib import admin

from .models import Equipment, Meal, StockMovement, StoreItem


class ReadOnly(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(StoreItem)
class StoreItemAdmin(ReadOnly):
    list_display = ("name", "unit", "category", "event")
    list_filter = ("event", "category")


@admin.register(StockMovement)
class StockMovementAdmin(ReadOnly):
    list_display = ("item", "kind", "quantity", "party", "recorded_by", "recorded_at", "voided_at")
    list_filter = ("kind", "item__event")


@admin.register(Equipment)
class EquipmentAdmin(ReadOnly):
    list_display = ("name", "quantity", "category", "source", "status", "event")
    list_filter = ("event", "category", "status")


@admin.register(Meal)
class MealAdmin(ReadOnly):
    list_display = ("day", "sitting", "group", "menu", "servings", "event")
    list_filter = ("event", "sitting")
