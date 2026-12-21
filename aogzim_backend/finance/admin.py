"""
Read-only in the Django admin.

The books are changed through the portal, where every change is checked
against the rules and written to the audit log. An admin edit would do
neither, so the admin can look but not touch.
"""

from django.contrib import admin

from .models import BudgetLine, Collection, CollectionAmount, Donation, Payout


class ReadOnly(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class AmountInline(admin.TabularInline):
    model = CollectionAmount
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(Collection)
class CollectionAdmin(ReadOnly):
    list_display = ("event", "day", "session", "kind", "recorded_by", "verified_at", "voided_at")
    list_filter = ("event", "kind", "session")
    inlines = [AmountInline]


@admin.register(Donation)
class DonationAdmin(ReadOnly):
    list_display = ("receipt_no", "event", "donor_name", "kind", "tender", "amount", "voided_at")
    list_filter = ("event", "kind")
    search_fields = ("receipt_no", "donor_name", "donor_phone")


class PayoutInline(admin.TabularInline):
    model = Payout
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(BudgetLine)
class BudgetLineAdmin(ReadOnly):
    list_display = ("description", "event", "category", "tender", "amount", "status", "voided_at")
    list_filter = ("event", "category", "status")
    inlines = [PayoutInline]
