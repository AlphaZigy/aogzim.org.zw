"""
The audit log, read-only by construction.

Section 11.3 requires that entries are not casually editable or deletable.
The model refuses both; this removes the buttons as well, so nobody has to
discover the rule by hitting it. This is the one table the developer cannot
change in the console: it is the record of everything else, and the chain
(chain.py) shows if it is changed anywhere else.
"""

from django.contrib import admin

from .models import AuditLog


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ["seq", "created_at", "actor_label", "action", "summary", "event"]
    list_filter = ["action", "event", "created_at"]
    search_fields = ["summary", "actor_label", "action", "target_label"]
    date_hierarchy = "created_at"
    readonly_fields = [field.name for field in AuditLog._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
