"""
The books in the system console.

The portal is where the books are kept: there, every change is checked
against the rules (two people, void-not-delete) and recorded. The console can
change them too, because the developer must be able to repair a mistake — but
an edit here skips the portal's checks, so it asks for a reason and is written
to the audit log with the old and new values (config/admin_audit.py). Prefer a
void in the portal to a delete here.
"""

from django.contrib import admin

from .models import BudgetLine, Collection, CollectionAmount, Donation, Payout


class AmountInline(admin.TabularInline):
    model = CollectionAmount
    extra = 0


@admin.register(Collection)
class CollectionAdmin(admin.ModelAdmin):
    list_display = ("event", "day", "session", "kind", "recorded_by", "verified_at", "voided_at")
    list_filter = ("event", "kind", "session")
    inlines = [AmountInline]


@admin.register(Donation)
class DonationAdmin(admin.ModelAdmin):
    list_display = ("receipt_no", "event", "donor_name", "kind", "tender", "amount", "voided_at")
    list_filter = ("event", "kind")
    search_fields = ("receipt_no", "donor_name", "donor_phone")


class PayoutInline(admin.TabularInline):
    model = Payout
    extra = 0


@admin.register(BudgetLine)
class BudgetLineAdmin(admin.ModelAdmin):
    list_display = ("description", "event", "category", "tender", "amount", "status", "voided_at")
    list_filter = ("event", "category", "status")
    inlines = [PayoutInline]
