"""
Deletes finished sign-in challenges.

    python manage.py purge_login_challenges [--days 7] [--dry-run]

One row is written for every code ever emailed, and a resend chain writes up to
four per sign-in. Nothing has ever deleted them. Each row carries the IP address
and browser of the person signing in, so the table is both the fastest-growing
one in the database and the one holding the most personal data for the least
reason — a challenge is worthless the moment it is used or expires.

Safe to run from cron nightly. Only rows past `--days` are touched, and a live
challenge is never older than TWO_FACTOR_CHAIN_MINUTES, so the default of a week
cannot interrupt a sign-in in progress.
"""

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import LoginChallenge
from common.console import use_utf8


class Command(BaseCommand):
    help = "Delete sign-in challenges older than a given age"

    def add_arguments(self, parser):
        parser.add_argument(
            "--days",
            type=int,
            default=7,
            help="Delete challenges created more than this many days ago (default 7).",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report what would go, delete nothing.",
        )

    def handle(self, *args, **options):
        use_utf8(self.stdout)

        days = options["days"]
        if days < 1:
            self.stderr.write(self.style.ERROR("--days must be at least 1."))
            return

        cutoff = timezone.now() - timedelta(days=days)
        stale = LoginChallenge.objects.filter(created_at__lt=cutoff)
        count = stale.count()

        if not count:
            self.stdout.write(f"Nothing older than {days} days. {LoginChallenge.objects.count()} kept.")
            return

        if options["dry_run"]:
            self.stdout.write(f"Would delete {count} challenge(s) created before {cutoff:%Y-%m-%d %H:%M}.")
            return

        stale.delete()
        self.stdout.write(
            self.style.SUCCESS(
                f"Deleted {count} challenge(s). {LoginChallenge.objects.count()} kept."
            )
        )
