"""
Changes belong in the portal, where they are checked. Editable here for
repairs; every edit is audited with a reason (config/admin_audit.py).
"""

from django.contrib import admin

from .models import Meeting, Session, Slot, Task


class SlotInline(admin.TabularInline):
    model = Slot
    extra = 0


@admin.register(Session)
class SessionAdmin(admin.ModelAdmin):
    list_display = ("title", "day", "starts_at", "event")
    list_filter = ("event",)
    inlines = [SlotInline]


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ("title", "event", "assignee", "assignee_name", "due_on", "done_at")
    list_filter = ("event", "category")


@admin.register(Meeting)
class MeetingAdmin(admin.ModelAdmin):
    list_display = ("title", "held_on", "event")
    list_filter = ("event",)
