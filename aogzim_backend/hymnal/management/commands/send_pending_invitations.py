"""
Sends the invitations the automatic run did not manage.

The invitation goes out on a background thread the moment somebody signs up.
A thread is not a queue: if the web process is recycled mid-send, or the mail
server was down for ten minutes, that attempt is simply gone and nothing
retries it.

This is what retries it. Run it from cron every fifteen minutes and the worst
case for a tester stops being "never" and becomes "a quarter of an hour":

    */15 * * * * cd /home/aogzimorg/api && \\
      /home/aogzimorg/virtualenv/api/3.12/bin/python manage.py send_pending_invitations

Safe to run as often as you like. It only picks up rows with a stamp missing,
and `invite()` skips whichever half has already gone out — so a tester whose
email landed but whose WhatsApp failed gets the WhatsApp, and not a second
email.
"""

from django.conf import settings
from django.core.management.base import BaseCommand

from common.console import use_utf8
from hymnal.invites import invite, pending


class Command(BaseCommand):
    help = "Send tester invitations that have not gone out yet."

    def add_arguments(self, parser):
        parser.add_argument(
            "--limit",
            type=int,
            default=50,
            help="Most to send in one run. Keeps a backlog from timing out.",
        )
        parser.add_argument(
            "--force",
            action="store_true",
            help="Send even with AUTO_INVITE_TESTERS switched off.",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Say who would be sent to, and send nothing.",
        )

    def handle(self, *args, **options):
        use_utf8(self.stdout, self.stderr)

        if not settings.AUTO_INVITE_TESTERS and not options["force"]:
            # Somebody who has turned invitations off did not mean "except
            # from cron, every fifteen minutes".
            self.stdout.write(
                self.style.WARNING(
                    "AUTO_INVITE_TESTERS is off, so nothing was sent. "
                    "Use --force to send anyway."
                )
            )
            return

        waiting = list(pending().order_by("created_at")[: options["limit"]])

        if not waiting:
            self.stdout.write("Nothing waiting. Every tester has been invited.")
            return

        self.stdout.write(self.style.MIGRATE_HEADING(f"{len(waiting)} waiting"))

        if options["dry_run"]:
            for signup in waiting:
                needs = []
                if not signup.invited_at:
                    needs.append("email")
                if signup.phone and not signup.whatsapp_invited_at:
                    needs.append("WhatsApp")
                self.stdout.write(f"  {signup.email} — {' and '.join(needs)}")
            self.stdout.write("Dry run: nothing was sent.")
            return

        emailed = messaged = 0
        failed = []

        for signup in waiting:
            # Never `resend=True` here. This runs every quarter of an hour,
            # and a tester whose WhatsApp failed would then be re-emailed on
            # every single run.
            outcome = invite(signup)
            emailed += 1 if outcome.emailed else 0
            messaged += 1 if outcome.messaged else 0
            for channel, reason in outcome.failures:
                failed.append(f"{signup.email} ({channel}): {reason}")

        self.stdout.write(self.style.SUCCESS(f"Emailed {emailed}, messaged {messaged}."))
        for line in failed:
            self.stdout.write(self.style.ERROR(line))
