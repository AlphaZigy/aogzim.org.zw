"""
Payments in the Django admin.

Money moves through `mark_paid`, `mark_failed` and `refund` on the model,
because each of those also updates every registration the payment covers —
editing the status field directly would leave a payment marked paid and
three children still pending. The console allows it for repairs, and every
edit is audited with a reason (config/admin_audit.py), but the portal is
where payments should be changed.
"""

from django.contrib import admin
from django.utils.html import format_html

from .models import Payment, PaymentItem, PaymentTransaction, ReceivingNumber


class PaymentItemInline(admin.TabularInline):
    model = PaymentItem
    extra = 0
    autocomplete_fields = ["registration"]
    readonly_fields = ["amount"]


class PaymentTransactionInline(admin.TabularInline):
    model = PaymentTransaction
    extra = 0
    fields = ["received_at", "kind", "provider_reference", "status_reported", "signature_valid", "processed"]
    readonly_fields = fields
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ["reference", "receipt_no", "event", "contact", "method", "state", "amount", "covers", "created_at"]
    list_filter = ["event", "method", "status"]
    search_fields = ["reference", "receipt_no", "ecocash_txn", "contact__full_name", "contact__phone"]
    date_hierarchy = "created_at"
    autocomplete_fields = ["event", "contact"]
    inlines = [PaymentItemInline, PaymentTransactionInline]
    readonly_fields = ["reference", "receipt_no", "receipt_seq", "created_at", "updated_at", "paid_at"]

    @admin.display(description="Status")
    def state(self, payment):
        colours = {"paid": "#1b7f3b", "pending": "#8a6d00", "failed": "#b3261e", "refunded": "#b3261e"}
        return format_html(
            '<span style="color:{}">{}</span>',
            colours.get(payment.status, "#333"),
            payment.get_status_display(),
        )

    @admin.display(description="Registrations")
    def covers(self, payment):
        return payment.items.count()


@admin.register(ReceivingNumber)
class ReceivingNumberAdmin(admin.ModelAdmin):
    """The EcoCash numbers, with their dates. Treasurers set these in the portal."""

    list_display = ["number", "account_name", "event", "in_use_from", "set_by"]
    list_filter = ["event"]
    search_fields = ["number", "account_name"]
    autocomplete_fields = ["event", "set_by"]


@admin.register(PaymentTransaction)
class PaymentTransactionAdmin(admin.ModelAdmin):
    """
    Every message the gateway sent, exactly as it sent it.

    Read-only. This is the evidence a dispute is argued from, and evidence
    that can be edited is not evidence.
    """

    list_display = ["received_at", "provider", "provider_reference", "kind", "status_reported", "signature_valid", "processed"]
    list_filter = ["provider", "kind", "processed", "signature_valid"]
    search_fields = ["provider_reference", "payment__reference"]
    date_hierarchy = "received_at"
    readonly_fields = [field.name for field in PaymentTransaction._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
