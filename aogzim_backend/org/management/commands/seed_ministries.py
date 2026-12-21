"""
The church's ministries, as a starting set.

    python manage.py seed_ministries

Unlike `seed_regions`, this only **adds what is missing**. Ministries are
managed by administrators in the portal: one created there is kept, and one an
administrator retired stays retired. Re-running it on every deploy is therefore
safe, and it never overrides a decision somebody made on purpose.
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from org.models import Ministry

MINISTRIES = [
    "Youth",
    "Mothers",
    "Men",
    "Girls",
    "Children's Church",
]


class Command(BaseCommand):
    help = "Create the church's starting ministries, if they are missing."

    @transaction.atomic
    def handle(self, *args, **options):
        say = self.stdout.write if options["verbosity"] else lambda *_a, **_k: None
        created = 0
        for name in MINISTRIES:
            # Matched on the name, ignoring case, so "youth" typed into the
            # admin is not joined by a second "Youth".
            if not Ministry.objects.filter(name__iexact=name).exists():
                Ministry.objects.create(name=name)
                created += 1
        say(self.style.SUCCESS(f"Ministries: {created} added, the rest already there."))
