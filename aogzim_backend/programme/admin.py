"""Read-only: changes go through the portal, where they are checked and audited."""

from django.contrib import admin

from .models import Meeting, Session, Slot, Task


class ReadOnly(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class SlotInline(admin.TabularInline):
    model = Slot
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(Session)
class SessionAdmin(ReadOnly):
    list_display = ("title", "day", "starts_at", "event")
    list_filter = ("event",)
    inlines = [SlotInline]


@admin.register(Task)
class TaskAdmin(ReadOnly):
    list_display = ("title", "event", "assignee", "assignee_name", "due_on", "done_at")
    list_filter = ("event", "category")


@admin.register(Meeting)
class MeetingAdmin(ReadOnly):
    list_display = ("title", "held_on", "event")
    list_filter = ("event",)
