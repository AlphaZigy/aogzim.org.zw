"""
Configuring an event.

Everything an event needs is edited from its own page: categories, pricing
periods, the questions on its form and who staffs it. Nesting them as inlines
rather than as separate list pages matters — the alternative is an
administrator setting up NYC 2026 across five screens and forgetting one, and
the one they forget is usually the pricing.
"""

from django.contrib import admin
from django.utils.html import format_html

from accounts.access import forget

from .models import (
    CategoryPrice,
    CustomField,
    CustomFieldOption,
    Event,
    EventCategory,
    EventUserAssignment,
    PricingPeriod,
)


class EventCategoryInline(admin.TabularInline):
    model = EventCategory
    extra = 1
    fields = ["name", "description", "order", "is_active"]


class PricingPeriodInline(admin.TabularInline):
    model = PricingPeriod
    extra = 1
    fields = ["name", "starts_on", "ends_on", "order", "price_summary"]
    readonly_fields = ["price_summary"]

    @admin.display(description="Prices")
    def price_summary(self, period):
        if not period.pk:
            return "Save the period, then set its prices below."
        prices = period.prices.select_related("category")
        if not prices:
            # Django 6 requires an argument: format_html() with none is an error.
            return format_html('<span style="color:#b3261e">{}</span>', "No prices set — registration will fail.")
        return ", ".join(f"{price.category.name} {price.amount}" for price in prices)


class CustomFieldInline(admin.TabularInline):
    model = CustomField
    extra = 0
    fields = ["order", "label", "key", "kind", "required", "is_active", "option_summary"]
    readonly_fields = ["option_summary"]

    @admin.display(description="Options")
    def option_summary(self, field):
        if not field.pk:
            return ""
        if not field.takes_options:
            return "—"
        values = list(field.options.values_list("value", flat=True))
        if not values:
            return format_html('<span style="color:#b3261e">{}</span>', "None yet — add them on the field’s own page.")
        return ", ".join(values)


class EventUserAssignmentInline(admin.TabularInline):
    model = EventUserAssignment
    fk_name = "event"
    extra = 1
    autocomplete_fields = ["user"]
    verbose_name_plural = "Organisers assigned to this event"


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = [
        "name",
        "code",
        "starts_on",
        "state",
        "registration_state",
        "registration_count",
        "payment_required",
    ]
    list_filter = ["is_active", "registration_open", "payment_required"]
    search_fields = ["name", "code", "venue"]
    prepopulated_fields = {"slug": ["name"]}
    date_hierarchy = "starts_on"
    inlines = [
        EventCategoryInline,
        PricingPeriodInline,
        CustomFieldInline,
        EventUserAssignmentInline,
    ]

    fieldsets = [
        (None, {"fields": ["name", "code", "slug", "description", "banner_image"]}),
        ("When and where", {"fields": ["starts_on", "ends_on", "venue"]}),
        (
            "Availability",
            {
                "fields": [
                    "is_active",
                    "registration_open",
                    "registration_opens_at",
                    "registration_closes_at",
                    "ignore_registration_window",
                    "capacity",
                ],
                "description": (
                    "<b>Active</b> and <b>registration open</b> are separate "
                    "questions. An event can be active with registration closed "
                    "(published, not yet open), or inactive and closed (last "
                    "year's)."
                ),
            },
        ),
        ("Money", {"fields": ["payment_required", "currency"]}),
        (
            "Organising contact",
            {"fields": ["department", "contact_name", "contact_phone", "contact_email"]},
        ),
        ("Record", {"fields": ["created_by", "created_at", "updated_at"], "classes": ["collapse"]}),
    ]
    readonly_fields = ["created_at", "updated_at"]

    @admin.display(description="Status")
    def state(self, event):
        return "Active" if event.is_active else "Archived"

    @admin.display(description="Registration")
    def registration_state(self, event):
        reason = event.registration_blocked_reason()
        if not reason:
            return format_html('<span style="color:#1b7f3b">{}</span>', "Open")
        return format_html('<span style="color:#8a6d00">{}</span>', reason)

    @admin.display(description="Registrations")
    def registration_count(self, event):
        return event.confirmed_or_pending_count

    def save_model(self, request, obj, form, change):
        if not change and obj.created_by_id is None:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        # Assignments decide who can reach this event; a stale cache would
        # leave a just-removed organiser with access for up to a minute.
        for assignment in form.instance.assignments.select_related("user"):
            forget(assignment.user)


class CategoryPriceInline(admin.TabularInline):
    model = CategoryPrice
    extra = 1
    autocomplete_fields = ["category"]


@admin.register(PricingPeriod)
class PricingPeriodAdmin(admin.ModelAdmin):
    list_display = ["name", "event", "starts_on", "ends_on", "current", "price_count"]
    list_filter = ["event"]
    search_fields = ["name", "event__name", "event__code"]
    inlines = [CategoryPriceInline]

    @admin.display(boolean=True, description="Current")
    def current(self, period):
        return period.is_current

    @admin.display(description="Prices")
    def price_count(self, period):
        return period.prices.count()


class CustomFieldOptionInline(admin.TabularInline):
    model = CustomFieldOption
    extra = 3


@admin.register(CustomField)
class CustomFieldAdmin(admin.ModelAdmin):
    list_display = ["label", "event", "kind", "required", "order", "is_active"]
    list_filter = ["event", "kind", "required", "is_active"]
    search_fields = ["label", "key", "event__name"]
    inlines = [CustomFieldOptionInline]

    def get_readonly_fields(self, request, obj=None):
        # The key is what answers are filed under. Changing it after answers
        # exist orphans every one of them, so it is only editable before the
        # field has been used.
        if obj and obj.values.exists():
            return ["key"]
        return []


@admin.register(EventCategory)
class EventCategoryAdmin(admin.ModelAdmin):
    list_display = ["name", "event", "order", "is_active"]
    list_filter = ["event", "is_active"]
    search_fields = ["name", "event__name"]


@admin.register(EventUserAssignment)
class EventUserAssignmentAdmin(admin.ModelAdmin):
    list_display = ["user", "event", "assigned_by", "created_at"]
    list_filter = ["event"]
    search_fields = ["user__email", "user__full_name", "event__name"]
    autocomplete_fields = ["user", "event"]

    def save_model(self, request, obj, form, change):
        if obj.assigned_by_id is None:
            obj.assigned_by = request.user
        super().save_model(request, obj, form, change)
        forget(obj.user)

    def delete_model(self, request, obj):
        user = obj.user
        super().delete_model(request, obj)
        forget(user)
