from django.contrib import admin

from .models import CheckIn


@admin.register(CheckIn)
class CheckInAdmin(admin.ModelAdmin):
    """Read-only: check-ins are made at the gate and undone in the portal."""

    list_display = ["registration", "event", "day", "scanned_at", "checked_in_by", "undone_at"]
    list_filter = ["event", "day", "method"]
    search_fields = ["registration__reference", "registration__attendee__full_name"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
