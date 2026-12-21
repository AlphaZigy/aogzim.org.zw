"""
The church's regions, as the registration form offers them.

These nine are the structure Assemblies of God Zimbabwe actually uses, and they
are here rather than in a fixture because the list has to exist on a fresh
install *before* the first person registers. Until this has run, the Region
dropdown on the registration form is empty and nobody can say where they are
from — which is the one field section 4 asks for by name.

Idempotent, so it is safe in the deploy script and safe to re-run.

**A region is never deleted, only deactivated.** Registrations point at these
rows and assemblies are PROTECTed by them, so removing one would either orphan
a year of reporting or refuse outright. `is_active=False` takes it out of the
dropdown while every registration that already names it still reports
correctly — which is exactly the difference the flag exists for.
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from org.models import Region

# The order they are listed in is not the order they are shown in: the API
# sorts by name, so a member scanning the dropdown finds theirs alphabetically.
REGIONS = [
    "Bulawayo",
    "Gokwe",
    "Greater Mashonaland",
    "Manicaland North",
    "Manicaland South",
    "Mashonaland West",
    "Masvingo",
    "Matebeleland North",
    "Matebeleland South",
]


class Command(BaseCommand):
    help = "Create the church's nine regions, and retire any others."

    def add_arguments(self, parser):
        parser.add_argument(
            "--keep-others",
            action="store_true",
            help="Leave regions outside the list active instead of retiring them.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        # Respected so a deploy script or a test can call this quietly.
        say = self.stdout.write if options["verbosity"] else lambda *_a, **_k: None
        created = revived = 0

        for name in REGIONS:
            region, made = Region.objects.get_or_create(name=name)
            if made:
                created += 1
                continue
            if not region.is_active:
                region.is_active = True
                region.save(update_fields=["is_active"])
                revived += 1

        say(
            self.style.SUCCESS(
                f"{len(REGIONS)} regions in place — {created} added, {revived} reactivated."
            )
        )

        if options["keep_others"]:
            return

        others = Region.objects.filter(is_active=True).exclude(name__in=REGIONS)
        for region in others:
            region.is_active = False
            region.save(update_fields=["is_active"])
            say(
                self.style.WARNING(
                    f"Retired {region.name!r} — {region.registrations.count()} registration(s) "
                    "still name it and are unaffected."
                )
            )
