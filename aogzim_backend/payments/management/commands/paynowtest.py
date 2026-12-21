"""
Proves the Paynow integration against the real service.

The one thing the test suite cannot do. Everything this project does *with*
Paynow's answers is covered by `payments/test_api.py`; whether Paynow accepts
what we send is only answerable by sending it.

    python manage.py paynowtest                 # check the configuration
    python manage.py paynowtest --initiate 1.00 # a real 1-dollar transaction

Run it on the server, in the app's virtualenv, before telling anyone that
online payment works. Until it has passed there, the integration is unproven.
"""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from common.console import use_utf8
from payments import paynow

ADVICE = {
    "hash": (
        "Almost always PAYNOW_INTEGRATION_KEY. Copy it again from the Paynow\n"
        "  dashboard — Integrations > your integration > Integration Key. It is\n"
        "  a long hyphenated string, not the numeric ID."
    ),
    "reach": (
        "Shared hosting sometimes blocks outbound HTTP. Ask the host whether\n"
        "  outbound connections to www.paynow.co.zw:443 are permitted."
    ),
}


class Command(BaseCommand):
    help = "Check the Paynow configuration, and optionally start a real transaction"

    def add_arguments(self, parser):
        parser.add_argument(
            "--initiate",
            metavar="AMOUNT",
            help="Start a genuine transaction for this amount and print the payment link.",
        )
        parser.add_argument(
            "--email",
            default="",
            help="The email Paynow sends the receipt to.",
        )

    def handle(self, *args, **options):
        use_utf8(self.stdout, self.stderr)
        self.report_settings()

        if not paynow.is_configured():
            raise CommandError(
                "Paynow is not configured. Set PAYNOW_INTEGRATION_ID and "
                "PAYNOW_INTEGRATION_KEY in .env, then restart: touch tmp/restart.txt"
            )

        self.check_hash()

        if options["initiate"]:
            self.initiate(options["initiate"], options["email"])
        else:
            self.stdout.write(
                "\nConfiguration looks right. To prove it end to end, run:\n"
                "  python manage.py paynowtest --initiate 1.00\n"
                "and pay the link it prints. Until that has settled, the\n"
                "integration is unproven.\n"
            )

    # ------------------------------------------------------------------

    def report_settings(self):
        self.stdout.write("\nIn effect right now:\n")
        integration = settings.PAYNOW_INTEGRATION_ID
        key = settings.PAYNOW_INTEGRATION_KEY

        for name, value in [
            ("PAYNOW_INTEGRATION_ID", integration or "(unset)"),
            ("PAYNOW_INTEGRATION_KEY", f"set, {len(key)} characters" if key else "EMPTY"),
            ("PAYNOW_RESULT_URL", settings.PAYNOW_RESULT_URL or "(unset)"),
            ("PAYNOW_RETURN_URL", settings.PAYNOW_RETURN_URL or "(unset)"),
        ]:
            self.stdout.write(f"  {name:24} {value}")

        if settings.PAYNOW_RESULT_URL.startswith("http://"):
            self.stdout.write(
                self.style.WARNING(
                    "\n  The result URL is not HTTPS. Paynow will post a payment result\n"
                    "  over plain HTTP, where anyone on the path can read it."
                )
            )
        if "localhost" in settings.PAYNOW_RESULT_URL or "127.0.0.1" in settings.PAYNOW_RESULT_URL:
            self.stdout.write(
                self.style.WARNING(
                    "\n  The result URL points at this machine. Paynow cannot reach it, so\n"
                    "  payments would only ever settle by polling — which works, but\n"
                    "  leaves a member waiting on a page rather than being told at once."
                )
            )

    def check_hash(self):
        """
        Signs a message and verifies it, which catches a mangled key.

        Not a test of Paynow — a test that the key survived being pasted into
        `.env`. A trailing newline or a stray space is the usual cause of a
        hash that Paynow rejects.
        """
        sample = {"reference": "SELFTEST", "amount": "1.00", "status": "Message"}
        sample["hash"] = paynow.sign(sample)

        if paynow.verify(sample):
            self.stdout.write(self.style.SUCCESS("\n  Hashing works with the configured key."))
        else:  # pragma: no cover - would mean sign and verify disagree
            raise CommandError("sign() and verify() disagree. This is a bug, not a setting.")

        key = settings.PAYNOW_INTEGRATION_KEY
        if key != key.strip():
            self.stdout.write(
                self.style.ERROR(
                    "  PAYNOW_INTEGRATION_KEY has whitespace around it. Paynow will\n"
                    "  reject every hash. Remove it from .env and restart."
                )
            )

    def initiate(self, amount, email):
        try:
            value = round(float(amount), 2)
        except ValueError as error:
            raise CommandError(f"{amount} is not an amount.") from error

        self.stdout.write(f"\nStarting a real {value:.2f} transaction …")

        try:
            browser_url, poll_url, raw = paynow.initiate(
                reference=f"SELFTEST-{int(value * 100)}",
                amount=value,
                email=email,
                description="Ultra-REG integration test",
            )
        except paynow.PaynowError as error:
            message = str(error)
            self.stdout.write(self.style.ERROR(f"\nPaynow refused: {message}"))
            if "verify" in message.lower() or "hash" in message.lower():
                self.stdout.write(f"\n  → {ADVICE['hash']}\n")
            elif "reach" in message.lower():
                self.stdout.write(f"\n  → {ADVICE['reach']}\n")
            raise CommandError("The transaction was not created.") from error

        self.stdout.write(self.style.SUCCESS("\nPaynow accepted it.\n"))
        self.stdout.write(f"  Pay here:  {browser_url}\n")
        self.stdout.write(f"  Poll URL:  {poll_url}\n")
        self.stdout.write(f"  Raw reply: {raw}\n")
        self.stdout.write(
            "\nPay it, then confirm two things:\n"
            "  1. The result URL was called — look for a PaymentTransaction row\n"
            "     in the admin under Payments > Payment transactions.\n"
            "  2. The status reads Paid.\n"
            "\nIf the transaction settles but no row appears, Paynow could not reach\n"
            "PAYNOW_RESULT_URL. Payments will still settle by polling, but more\n"
            "slowly — fix the URL rather than living with it.\n"
        )
