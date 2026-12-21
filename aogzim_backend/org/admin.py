"""Regions and assemblies — the lists every report is grouped by."""

from django.contrib import admin

from .models import Assembly, Ministry, Region


@admin.register(Ministry)
class MinistryAdmin(admin.ModelAdmin):
    list_display = ["name", "is_active"]
    list_filter = ["is_active"]
    search_fields = ["name"]
    prepopulated_fields = {"slug": ["name"]}


class AssemblyInline(admin.TabularInline):
    model = Assembly
    extra = 1
    fields = ["name", "town", "is_active"]


@admin.register(Region)
class RegionAdmin(admin.ModelAdmin):
    list_display = ["name", "code", "assembly_count", "is_active"]
    list_filter = ["is_active"]
    search_fields = ["name", "code"]
    prepopulated_fields = {"slug": ["name"]}
    inlines = [AssemblyInline]

    @admin.display(description="Assemblies")
    def assembly_count(self, region):
        return region.assemblies.count()


@admin.register(Assembly)
class AssemblyAdmin(admin.ModelAdmin):
    list_display = ["name", "region", "town", "is_active"]
    list_filter = ["region", "is_active"]
    search_fields = ["name", "town", "region__name"]
    autocomplete_fields = ["region"]
