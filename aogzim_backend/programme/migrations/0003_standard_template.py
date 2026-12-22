"""
The starter plan: what a camp or convention of the church needs, and when.

Days are counted back from the event's first day; negative numbers are during
or after it. The team edits the plan once it is applied — this only saves
remembering the obvious things and their order.
"""

from django.db import migrations

NAME = "Camp or convention"

# (title, category, starts_before, due_before, milestone, waits for [positions], details)
ITEMS = [
    ("Dates, theme and budget agreed", "admin", None, 106, True, [], "The events team signs off the outline."),
    ("Book the venue", "logistics", 105, 90, False, [0], "Deposit paid, booking in writing."),
    ("Venue confirmed", "logistics", None, 90, True, [1], ""),
    ("Invite speakers", "programme", 100, 75, False, [0], ""),
    ("Set prices and open registration", "admin", 89, 75, False, [0, 2], "Categories, early-bird dates, EcoCash number."),
    ("Registration open", "admin", None, 75, True, [4], ""),
    ("Arrange transport", "logistics", 60, 30, False, [2], "Buses from the regions, drivers, fuel."),
    ("Catering: menu and supplier", "catering", 60, 30, False, [2], "Quotes from at least two suppliers."),
    ("Sound, lights and stage", "technical", 45, 21, False, [2], ""),
    ("Draft the programme", "programme", 45, 21, False, [3], "Sessions, MCs, speakers, regions' items."),
    ("Security and first aid", "security", 30, 14, False, [2], ""),
    ("Publish the programme", "programme", None, 14, True, [9], ""),
    ("Buy and store supplies", "logistics", 21, 7, False, [7], "Into the storeroom, counted in."),
    ("Close early-bird prices", "finance", None, 30, False, [5], ""),
    ("Print badges and signs", "admin", 7, 2, False, [5], ""),
    ("Final team meeting", "admin", None, 3, False, [6, 8, 9, 10], "Roles at the gate, desk, store and kitchen."),
    ("Ready to start", "admin", None, 1, True, [12, 14, 15], ""),
    ("Close the books", "finance", -2, -14, False, [], "Every payment checked, spending paid, books closed."),
    ("Close-out report and lessons learned", "admin", -15, -21, False, [17], ""),
]


def add(apps, schema_editor):
    PlanTemplate = apps.get_model("programme", "PlanTemplate")
    PlanTemplateItem = apps.get_model("programme", "PlanTemplateItem")
    template, created = PlanTemplate.objects.get_or_create(
        name=NAME,
        defaults={"description": "The usual plan for a camp or convention, from booking the venue to the close-out."},
    )
    if not created:
        return
    for position, (title, category, starts, due, milestone, waits, details) in enumerate(ITEMS):
        PlanTemplateItem.objects.create(
            template=template,
            position=position,
            title=title,
            category=category,
            starts_before=starts,
            due_before=due,
            is_milestone=milestone,
            depends_on=waits,
            details=details,
        )


def remove(apps, schema_editor):
    apps.get_model("programme", "PlanTemplate").objects.filter(name=NAME).delete()


class Migration(migrations.Migration):
    dependencies = [("programme", "0002_planning_timeline")]
    operations = [migrations.RunPython(add, remove)]
