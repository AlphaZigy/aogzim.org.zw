"""
Contacts, attendees and registrations in the Django admin.

The list is built around the questions a registration desk actually asks: who
is this, which event, are they paid, and what did they answer. The custom-field
answers appear inline so a T-shirt count does not require an export.
"""

from django.contrib import admin
from django.utils.html import format_html

from .models import Attendee, Contact, Correction, Registration, RegistrationFieldValue


class AttendeeInline(admin.TabularInline):
    model = Attendee
    extra = 0
    fields = ["full_name", "gender", "date_of_birth", "region", "assembly"]
    autocomplete_fields = ["region", "assembly"]
    show_change_link = True


@admin.register(Contact)
class ContactAdmin(admin.ModelAdmin):
    list_display = ["full_name", "phone", "email", "attendee_count", "created_at"]
    search_fields = ["full_name", "phone", "email"]
    inlines = [AttendeeInline]
    readonly_fields = ["created_at", "updated_at"]

    @admin.display(description="Attendees")
    def attendee_count(self, contact):
        return contact.attendees.count()


@admin.register(Attendee)
class AttendeeAdmin(admin.ModelAdmin):
    list_display = ["full_name", "contact", "gender", "region", "assembly", "registration_count"]
    list_filter = ["gender", "region"]
    search_fields = ["full_name", "phone", "email", "contact__full_name", "contact__phone"]
    autocomplete_fields = ["contact", "region", "assembly"]
    readonly_fields = ["created_at", "updated_at"]

    @admin.display(description="Registrations")
    def registration_count(self, attendee):
        return attendee.registrations.count()


class RegistrationFieldValueInline(admin.TabularInline):
    model = RegistrationFieldValue
    extra = 0
    fields = ["field_label", "field_key", "value"]
    readonly_fields = ["field_key"]


class CorrectionInline(admin.TabularInline):
    """The portal's correction history. Shown, not edited: it is the record."""

    model = Correction
    extra = 0
    fields = ["made_at", "label", "before", "after", "reason", "made_by"]
    readonly_fields = fields
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Correction)
class CorrectionAdmin(admin.ModelAdmin):
    list_display = ["made_at", "registration", "label", "before", "after", "made_by"]
    list_filter = ["field"]
    search_fields = ["registration__reference", "before", "after", "reason"]
    date_hierarchy = "made_at"
    autocomplete_fields = ["registration", "made_by"]


@admin.register(Registration)
class RegistrationAdmin(admin.ModelAdmin):
    list_display = [
        "reference",
        "attendee",
        "event",
        "category",
        "state",
        "money",
        "contact",
        "created_at",
    ]
    list_filter = ["event", "status", "payment_status", "category", "region", "source"]
    search_fields = [
        "reference",
        "attendee__full_name",
        "contact__full_name",
        "contact__phone",
        "attendee__phone",
    ]
    date_hierarchy = "created_at"
    autocomplete_fields = ["event", "attendee", "contact", "category", "region", "assembly"]
    inlines = [RegistrationFieldValueInline, CorrectionInline]

    fieldsets = [
        (None, {"fields": ["reference", "event", "attendee", "contact", "category"]}),
        ("Where they are from", {"fields": ["region", "assembly"]}),
        (
            "Status",
            {
                "fields": ["status", "payment_status", "confirmed_at", "cancelled_at", "cancel_reason"],
                "description": (
                    "These are two independent questions. A cancelled "
                    "registration whose payment was already taken is a real "
                    "state, and one field could not hold it."
                ),
            },
        ),
        (
            "Price",
            {
                "fields": ["amount", "currency", "pricing_period", "priced_on"],
                "description": (
                    "Locked when the registration was created. Editing the "
                    "amount is a deliberate financial adjustment."
                ),
            },
        ),
        ("Record", {"fields": ["source", "created_by", "notes", "created_at", "submitted_ip", "user_agent"], "classes": ["collapse"]}),
    ]
    readonly_fields = ["reference", "created_at", "submitted_ip", "user_agent", "confirmed_at"]

    @admin.display(description="Status")
    def state(self, registration):
        colours = {
            Registration.Status.CONFIRMED: "#1b7f3b",
            Registration.Status.PENDING: "#8a6d00",
            Registration.Status.CANCELLED: "#b3261e",
        }
        return format_html(
            '<span style="color:{}">{}</span>',
            colours.get(registration.status, "#333"),
            registration.get_status_display(),
        )

    @admin.display(description="Payment")
    def money(self, registration):
        return f"{registration.currency} {registration.amount} · {registration.get_payment_status_display()}"

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .select_related("attendee", "contact", "event", "category", "region")
        )
