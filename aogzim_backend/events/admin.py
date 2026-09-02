import csv

from django.contrib import admin
from django.http import HttpResponse
from django.utils import timezone

from .models import Event, Registration


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ["title", "starts_on", "venue", "status", "registered", "open_now"]
    list_filter = ["status", "starts_on"]
    search_fields = ["title", "venue"]
    prepopulated_fields = {"slug": ["title"]}

    fieldsets = [
        (None, {"fields": ["title", "slug", "subtitle", "description", "banner_image"]}),
        ("When and where", {"fields": ["venue", "starts_on", "ends_on"]}),
        (
            "Registration",
            {
                "fields": [
                    "status",
                    "registration_opens",
                    "registration_closes",
                    "capacity",
                    "fee_note",
                ]
            },
        ),
        (
            "Questions to ask delegates",
            {
                "description": "Only the questions this event actually needs. "
                "Name, phone, assembly and region are always asked.",
                "fields": [
                    "asks_travel_dates",
                    "asks_accommodation",
                    "asks_dietary",
                    "asks_medical",
                    "asks_emergency_contact",
                ],
            },
        ),
    ]

    @admin.display(description="Registered")
    def registered(self, obj):
        if obj.capacity:
            return f"{obj.registration_count} / {obj.capacity}"
        return obj.registration_count

    @admin.display(description="Accepting registrations", boolean=True)
    def open_now(self, obj):
        return obj.registration_open


@admin.register(Registration)
class RegistrationAdmin(admin.ModelAdmin):
    list_display = [
        "reference",
        "full_name",
        "phone",
        "event",
        "assembly",
        "region",
        "status",
        "created_at",
    ]
    list_filter = ["event", "status", "region", "accommodation_needed", "age_group", "gender"]
    search_fields = ["reference", "full_name", "phone", "email", "assembly"]
    date_hierarchy = "created_at"
    list_select_related = ["event"]
    actions = ["export_csv", "mark_confirmed", "mark_checked_in", "mark_cancelled"]

    readonly_fields = ["reference", "created_at", "checked_in_at", "submitted_ip", "user_agent"]

    fieldsets = [
        (None, {"fields": ["reference", "event", "status"]}),
        ("Delegate", {"fields": ["full_name", "phone", "email", "gender", "age_group"]}),
        ("Church", {"fields": ["assembly", "region"]}),
        (
            "Logistics",
            {
                "fields": [
                    "arrival_date",
                    "departure_date",
                    "accommodation_needed",
                    "dietary_needs",
                    "medical_notes",
                ]
            },
        ),
        ("Emergency contact", {"fields": ["emergency_contact_name", "emergency_contact_phone"]}),
        ("Office", {"fields": ["admin_notes", "checked_in_at"]}),
        (
            "Submission",
            {"classes": ["collapse"], "fields": ["created_at", "submitted_ip", "user_agent"]},
        ),
    ]

    @admin.action(description="Export selected as CSV")
    def export_csv(self, request, queryset):
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        stamp = timezone.now().strftime("%Y%m%d")
        response["Content-Disposition"] = f'attachment; filename="registrations-{stamp}.csv"'
        # Excel on a Windows machine at the church office needs the BOM to read
        # the accented names as UTF-8 rather than mojibake.
        response.write("﻿")

        columns = [
            "reference", "event", "full_name", "phone", "email", "gender", "age_group",
            "assembly", "region", "arrival_date", "departure_date", "accommodation_needed",
            "dietary_needs", "medical_notes", "emergency_contact_name",
            "emergency_contact_phone", "status", "created_at",
        ]
        writer = csv.writer(response)
        writer.writerow(column.replace("_", " ").title() for column in columns)

        for registration in queryset.select_related("event"):
            writer.writerow(
                [
                    registration.event.title if column == "event"
                    else getattr(registration, column)
                    for column in columns
                ]
            )
        return response

    @admin.action(description="Mark as confirmed")
    def mark_confirmed(self, request, queryset):
        updated = queryset.update(status=Registration.Status.CONFIRMED)
        self.message_user(request, f"{updated} confirmed.")

    @admin.action(description="Mark as checked in")
    def mark_checked_in(self, request, queryset):
        updated = queryset.update(
            status=Registration.Status.CHECKED_IN, checked_in_at=timezone.now()
        )
        self.message_user(request, f"{updated} checked in.")

    @admin.action(description="Mark as cancelled")
    def mark_cancelled(self, request, queryset):
        updated = queryset.update(status=Registration.Status.CANCELLED)
        self.message_user(request, f"{updated} cancelled.")
