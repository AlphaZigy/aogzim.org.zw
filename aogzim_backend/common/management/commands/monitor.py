"""
Watches the system and emails when something goes wrong — and when it is put
right. Hourly, from cron:

    python manage.py monitor             email only when something changed
    python manage.py monitor --report    always email the full state (e.g. weekly)
    python manage.py monitor --print     print, send nothing

It runs the same checks as the console's Health page — database, migrations,
the audit chain and its daily seal, backups and the restore test, debug mode,
email, disk space, recent errors — plus the money: payments stuck waiting for
days, and events finished a fortnight ago whose books are still open.

Only changes are emailed, so a problem is reported once rather than every
hour; the state is kept in BACKUP_DIR/monitor-state.json.
"""

import json
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import BaseCommand
from django.utils import timezone

STATE_FILE = "monitor-state.json"


def money_checks():
    from events.models import Event
    from payments.models import Payment

    checks = []
    stale = timezone.now() - timedelta(days=3)
    waiting = Payment.objects.filter(
        status=Payment.Status.PENDING, method=Payment.Method.ECOCASH, created_at__lt=stale
    ).count()
    if waiting:
        checks.append(("EcoCash waiting", "warn",
                       f"{waiting} EcoCash payment(s) captured over 3 days ago are still not checked.",
                       "The treasurer checks them under Payments → To check."))
    held = Payment.objects.filter(
        status=Payment.Status.PAID, method=Payment.Method.CASH, verified_at__isnull=True, paid_at__lt=stale
    ).count()
    if held:
        checks.append(("Cash not handed in", "warn",
                       f"{held} cash payment(s) taken over 3 days ago are not yet handed in.",
                       "Organisers hand the cash to the treasurer, who marks it received."))
    finished = timezone.localdate() - timedelta(days=14)
    open_books = [
        e.name for e in Event.objects.filter(books_closed_at__isnull=True, payment_required=True)
        if (e.ends_on or e.starts_on) and (e.ends_on or e.starts_on) < finished and e.payments.exists()
    ]
    if open_books:
        checks.append(("Books still open", "warn",
                       f"Finished over two weeks ago, books not closed: {', '.join(open_books[:5])}.",
                       "The treasurer closes the books from the event's page."))
    return checks


class Command(BaseCommand):
    help = "Check the system's health and email the people in MONITOR_EMAILS when it changes."

    def add_arguments(self, parser):
        parser.add_argument("--report", action="store_true", help="Email the full state regardless.")
        parser.add_argument("--print", action="store_true", dest="just_print", help="Print only.")

    def handle(self, *args, **options):
        from config.admin_site import health_checks

        checks = [(c["name"], c["state"], c["detail"], c["fix"]) for c in health_checks()]
        checks += money_checks()
        now = {name: {"state": state, "detail": detail} for name, state, detail, _fix in checks}
        fixes = {name: fix for name, _s, _d, fix in checks}

        folder = Path(settings.BACKUP_DIR)
        folder.mkdir(parents=True, exist_ok=True)
        state_path = folder / STATE_FILE
        try:
            before = json.loads(state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            before = {}

        worse = [n for n, v in now.items() if v["state"] != "good" and before.get(n, {}).get("state") != v["state"]]
        better = [n for n, v in before.items() if v["state"] != "good" and now.get(n, {}).get("state", "good") == "good"]
        bad = [n for n, v in now.items() if v["state"] == "bad"]
        warn = [n for n, v in now.items() if v["state"] == "warn"]

        lines = []
        if worse:
            lines.append("Needs attention:")
            for name in worse:
                lines.append(f"  [{now[name]['state'].upper()}] {name}: {now[name]['detail']}")
                if fixes.get(name):
                    lines.append(f"      What to do: {fixes[name]}")
        if better:
            lines.append("Put right since the last check:")
            lines += [f"  [OK] {name}" for name in better]
        if options["report"] or not lines:
            lines.append("Every check:")
            lines += [f"  [{v['state'].upper()}] {n}: {v['detail']}" for n, v in now.items()]

        body = "\n".join(lines)
        if options["just_print"]:
            self.stdout.write(body)
            return

        state_path.write_text(json.dumps(now, indent=2), encoding="utf-8")
        recipients = settings.MONITOR_EMAILS or settings.AUDIT_SEAL_EMAILS
        if not (worse or better or options["report"]):
            self.stdout.write(f"No change: {len(bad)} problem(s), {len(warn)} warning(s).")
            return
        if not recipients:
            self.stderr.write("Nobody to tell: set MONITOR_EMAILS.\n" + body)
            return
        subject = (
            f"Mashava Ultra: {len(bad)} problem(s) need attention" if bad
            else f"Mashava Ultra: {len(warn)} warning(s)" if warn
            else "Mashava Ultra: all checks are good"
        )
        send_mail(
            subject,
            "This is the Mashava Ultra system monitor.\n\n" + body
            + "\n\nThe full picture is on the system console's Health page.\n",
            settings.DEFAULT_FROM_EMAIL,
            recipients,
        )
        self.stdout.write(f"Sent to {', '.join(recipients)}: {subject}")
