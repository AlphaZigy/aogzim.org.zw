from django.contrib import admin
from django.utils.html import format_html

from .models import InboundMessage, OutboundMessage


@admin.register(InboundMessage)
class InboundMessageAdmin(admin.ModelAdmin):
    list_display = ["received_at", "from_number", "who", "preview", "handled"]
    list_filter = ["handled", "channel", "received_at"]
    search_fields = ["from_number", "body", "profile_name", "message_sid"]
    list_editable = ["handled"]
    readonly_fields = [
        "channel", "from_number", "to_number", "body",
        "message_sid", "profile_name", "received_at",
    ]

    @admin.display(description="Message")
    def preview(self, obj):
        return obj.body[:70] + ("…" if len(obj.body) > 70 else "")

    @admin.display(description="Tester")
    def who(self, obj):
        signup = obj.tester
        if signup:
            return format_html("<strong>{}</strong>", signup.full_name)
        return obj.profile_name or "—"

    def has_add_permission(self, request):
        return False


@admin.register(OutboundMessage)
class OutboundMessageAdmin(admin.ModelAdmin):
    """What we sent, and whether it actually arrived."""

    list_display = ["created_at", "to_number", "outcome", "purpose", "message_sid"]
    list_filter = ["status", "channel", "created_at"]
    search_fields = ["to_number", "message_sid", "body", "error_code"]
    readonly_fields = [
        "channel", "to_number", "body", "message_sid", "status",
        "error_code", "error_message", "purpose", "created_at", "updated_at",
    ]

    @admin.display(description="Outcome", ordering="status")
    def outcome(self, obj):
        if obj.arrived:
            return format_html('<span style="color:#0a7">{}</span>', obj.get_status_display())
        if obj.gave_up:
            detail = f"{obj.get_status_display()} ({obj.error_code})" if obj.error_code else obj.get_status_display()
            return format_html('<span style="color:#b00;font-weight:bold">{}</span>', detail)
        return obj.get_status_display()

    def has_add_permission(self, request):
        return False
