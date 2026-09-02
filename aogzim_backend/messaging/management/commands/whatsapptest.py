"""
Answers "the admin said sent, so why did nothing arrive?".

Sends one WhatsApp message and then asks Twilio what became of it, rather than
stopping at "accepted". Run it on the server, in the app's virtualenv:

    python manage.py whatsapptest +263771234567
    python manage.py whatsapptest +263771234567 --recent   # the last 20 sends
"""

import time

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from common.console import use_utf8
from messaging.whatsapp import WhatsAppNotConfigured, describe_error, is_configured, to_whatsapp

# What a final status means, in words rather than jargon.
OUTCOMES = {
    "delivered": "delivered to the handset",
    "read": "delivered and read",
    "sent": "handed to WhatsApp, not yet confirmed delivered",
    "queued": "still queued at Twilio",
    "accepted": "accepted, not yet queued",
    "failed": "FAILED — never left Twilio",
    "undelivered": "UNDELIVERED — WhatsApp refused it",
}

# The codes that actually come up, and what to do about each.
ADVICE = {
    "63016": (
        "Freeform message outside the 24-hour window.\n"
        "      An approved SENDER is not the same as an approved TEMPLATE. To message\n"
        "      someone who has not written to you in the last 24 hours you need a\n"
        "      content template approved by Meta, then set TWILIO_CONTENT_SID."
    ),
    "63024": "The recipient number is not registered on WhatsApp.",
    "63003": "Twilio could not find that recipient — check the country code.",
    "21211": "Twilio considers that number invalid. It must be full international format.",
    "63007": "TWILIO_WHATSAPP_FROM is not a WhatsApp sender on this account.",
    "63015": "The template exists but its variables do not match what was sent.",
    "1370x": "A Meta policy or quality restriction on the sender.",
}


class Command(BaseCommand):
    help = "Send one WhatsApp message and report what actually happened to it"

    def add_arguments(self, parser):
        parser.add_argument("to", nargs="?", help="Recipient in full international format.")
        parser.add_argument("--recent", action="store_true", help="Show the last 20 messages instead.")
        parser.add_argument("--wait", type=int, default=25, help="Seconds to wait for an outcome.")

    def handle(self, *args, **options):
        use_utf8(self.stdout, self.stderr)
        self.report_settings()

        if not is_configured():
            raise CommandError(
                "Twilio is not configured. Set TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN and\n"
                "TWILIO_WHATSAPP_FROM in .env, then restart: touch tmp/restart.txt"
            )

        from twilio.rest import Client

        client = Client(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN)

        if options["recent"]:
            return self.show_recent(client)

        if not options["to"]:
            raise CommandError("Give a number to send to, or use --recent.")

        self.send_and_follow(client, options["to"], options["wait"])

    # -------------------------------------------------------- reporting ----

    def report_settings(self):
        sid = settings.TWILIO_ACCOUNT_SID
        self.stdout.write("\nIn effect right now:\n")
        for key, value in [
            ("TWILIO_ACCOUNT_SID", f"{sid[:6]}…{sid[-4:]}" if sid else "(unset)"),
            ("TWILIO_AUTH_TOKEN", "set" if settings.TWILIO_AUTH_TOKEN else "EMPTY"),
            ("TWILIO_WHATSAPP_FROM", settings.TWILIO_WHATSAPP_FROM or "(unset)"),
            ("TWILIO_CONTENT_SID", settings.TWILIO_CONTENT_SID or "(none — sending freeform text)"),
            ("TWILIO_CONTENT_VARIABLES", settings.TWILIO_CONTENT_VARIABLES if settings.TWILIO_CONTENT_SID else "(not used)"),
            ("status callback", settings.TWILIO_STATUS_CALLBACK_URL or "(unset — outcomes will not be recorded)"),
        ]:
            self.stdout.write(f"  {key:22} {value}")

        if settings.TWILIO_WHATSAPP_FROM and not settings.TWILIO_WHATSAPP_FROM.startswith("whatsapp:"):
            self.stdout.write(
                self.style.ERROR(
                    "\n  TWILIO_WHATSAPP_FROM is missing the whatsapp: prefix — it must read\n"
                    f"  whatsapp:{settings.TWILIO_WHATSAPP_FROM}"
                )
            )

    def show_recent(self, client):
        self.stdout.write(self.style.NOTICE("\nThe last 20 messages Twilio has for this account:\n"))
        for message in client.messages.list(limit=20):
            code = str(message.error_code or "")
            line = (
                f"  {message.date_created:%d %b %H:%M}  {str(message.to):22} "
                f"{message.status:12} {code}"
            )
            failed = message.status in {"failed", "undelivered"}
            self.stdout.write(self.style.ERROR(line) if failed else line)
            if code and code in ADVICE:
                self.stdout.write(f"      → {ADVICE[code]}")

    # ----------------------------------------------------------- sending ----

    def send_and_follow(self, client, to, wait):
        from messaging.whatsapp import send_whatsapp

        body = (
            "AOG Zimbabwe test message. If you can read this, WhatsApp sending works."
        )
        self.stdout.write(f"\nSending to {to} …")

        try:
            sid = send_whatsapp(to, body, purpose="test")
        except WhatsAppNotConfigured as error:
            raise CommandError(str(error)) from error
        except Exception as error:  # noqa: BLE001 - reported, not raised
            self.stdout.write(self.style.ERROR(f"\nRefused outright: {describe_error(error)}"))
            raise CommandError("Twilio would not accept the message.") from error

        self.stdout.write(f"  accepted as {sid}\n")
        self.stdout.write(
            "  Note: 'accepted' only means Twilio took it. Delivery is decided next,\n"
            "  and that is where a send that looks fine actually fails.\n"
        )

        self.follow(client, sid, wait)

    def follow(self, client, sid, wait):
        """Polls until the outcome is final, or the wait runs out."""
        self.stdout.write("Waiting for the outcome …\n")
        final = {"delivered", "read", "failed", "undelivered"}
        status = None
        deadline = time.time() + wait

        while time.time() < deadline:
            time.sleep(3)
            message = client.messages(sid).fetch()
            if message.status != status:
                status = message.status
                self.stdout.write(f"  {status:12} {OUTCOMES.get(status, '')}")
            if status in final:
                break

        message = client.messages(sid).fetch()
        code = str(message.error_code or "")

        if message.status in {"delivered", "read"}:
            self.stdout.write(self.style.SUCCESS(f"\nIt arrived ({message.status}).\n"))
            return

        if message.status in {"failed", "undelivered"}:
            self.stdout.write(self.style.ERROR(f"\nIt did not arrive: {message.status}"))
            if code:
                self.stdout.write(self.style.ERROR(f"Twilio error {code}: {message.error_message or ''}"))
                if code in ADVICE:
                    self.stdout.write(f"\n  → {ADVICE[code]}\n")
            return

        self.stdout.write(
            self.style.WARNING(
                f"\nStill {message.status} after {wait}s. That is not a failure yet — "
                "run\n  python manage.py whatsapapptest --recent\nin a minute to see where it ended up."
            ).replace("whatsapapptest", "whatsapptest")
        )
