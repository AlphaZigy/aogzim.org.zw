from django.contrib import admin

from .models import CheckIn


@admin.register(CheckIn)
class CheckInAdmin(admin.ModelAdmin):
    """
    Check-ins are made at the gate and undone in the portal. Editable here for
    repairs only; every edit is audited with a reason (config/admin_audit.py).
    """

    list_display = ["registration", "event", "day", "scanned_at", "checked_in_by", "undone_at"]
    list_filter = ["event", "day", "method"]
    search_fields = ["registration__reference", "registration__attendee__full_name"]
