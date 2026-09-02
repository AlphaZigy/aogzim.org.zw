"""
Answers "the admin said sent, so where is it?".

Prints the mail settings actually in effect, then sends one real message and
reports what the server said. Run it on the server, in the app's virtualenv:

    python manage.py mailtest you@example.com
    python manage.py mailtest you@example.com --debug     # the SMTP transcript
    python manage.py mailtest you@example.com --as invitation
"""

import smtplib
import ssl
import sys
import traceback

from django.conf import settings
from django.core.mail import EmailMultiAlternatives, get_connection
from django.core.management.base import BaseCommand, CommandError

from common.console import use_utf8
from common.mail import reply_to_for, sender_for


class Command(BaseCommand):
    help = "Send a test message and report exactly what the mail server did"

    def add_arguments(self, parser):
        parser.add_argument("to", help="Address to send the test to.")
        parser.add_argument(
            "--as",
            dest="purpose",
            default="invitation",
            help="Which sender to use: invitation, notification, security.",
        )
        parser.add_argument(
            "--debug",
            action="store_true",
            help="Print the raw SMTP conversation, including what the server "
            "says about the From address.",
        )

    def handle(self, *args, **options):
        use_utf8(self.stdout, self.stderr)
        purpose = options["purpose"]

        self.report_settings(purpose)

        if "console" in settings.EMAIL_BACKEND or "locmem" in settings.EMAIL_BACKEND:
            raise CommandError(
                "EMAIL_ENABLED is off, so nothing is delivered — messages are written\n"
                "to the log instead. This is the usual reason a send 'succeeds' and\n"
                "never arrives. Set EMAIL_ENABLED=True in .env, then restart the app:\n"
                "    mkdir -p tmp && touch tmp/restart.txt"
            )

        if options["debug"]:
            self.smtp_transcript(options["to"], purpose)

        self.send(options["to"], purpose)

    # -------------------------------------------------------- reporting ----

    def report_settings(self, purpose):
        rows = [
            ("EMAIL_BACKEND", settings.EMAIL_BACKEND.rsplit(".", 2)[-2]),
            ("EMAIL_HOST", settings.EMAIL_HOST or "(unset)"),
            ("EMAIL_PORT", settings.EMAIL_PORT),
            ("EMAIL_USE_SSL", settings.EMAIL_USE_SSL),
            ("EMAIL_USE_TLS", settings.EMAIL_USE_TLS),
            ("EMAIL_HOST_USER", settings.EMAIL_HOST_USER or "(unset)"),
            ("EMAIL_HOST_PASSWORD", "set" if settings.EMAIL_HOST_PASSWORD else "EMPTY"),
            ("", ""),
            (f"From ({purpose})", sender_for(purpose)),
            ("Reply-To", reply_to_for(purpose) or "(none)"),
            ("DEFAULT_FROM_EMAIL", settings.DEFAULT_FROM_EMAIL),
        ]
        self.stdout.write("\nIn effect right now:\n")
        for key, value in rows:
            self.stdout.write(f"  {key:22} {value}" if key else "")

        if settings.EMAIL_USE_SSL and settings.EMAIL_USE_TLS:
            self.stdout.write(self.style.ERROR("  both SSL and TLS are on — Django will refuse this"))
        if not settings.EMAIL_HOST_PASSWORD:
            self.stdout.write(self.style.WARNING("\n  the password is empty; authentication will fail"))

        # The mismatch that makes a server accept a message and drop it.
        sender = sender_for(purpose)
        address = sender.split("<")[-1].rstrip(">").strip()
        if settings.EMAIL_HOST_USER and address.lower() != settings.EMAIL_HOST_USER.lower():
            self.stdout.write(
                self.style.WARNING(
                    f"\n  Note: sending as {address} while authenticated as "
                    f"{settings.EMAIL_HOST_USER}.\n"
                    "  Most cPanel hosts allow this for addresses on the same domain, but\n"
                    "  some accept the message and then silently discard it. If this test\n"
                    f"  arrives only when From matches, set INVITATION_FROM_EMAIL to the\n"
                    "  authenticated address."
                )
            )

    # ---------------------------------------------------------- sending ----

    def smtp_transcript(self, to, purpose):
        """The raw conversation — this is where a rejected From shows up."""
        self.stdout.write(self.style.NOTICE("\nSMTP transcript\n"))
        sender = sender_for(purpose).split("<")[-1].rstrip(">").strip()

        try:
            if settings.EMAIL_USE_SSL:
                server = smtplib.SMTP_SSL(
                    settings.EMAIL_HOST, settings.EMAIL_PORT,
                    timeout=20, context=ssl.create_default_context(),
                )
            else:
                server = smtplib.SMTP(settings.EMAIL_HOST, settings.EMAIL_PORT, timeout=20)
            server.set_debuglevel(1)
            with server:
                server.ehlo()
                if settings.EMAIL_USE_TLS:
                    server.starttls(context=ssl.create_default_context())
                    server.ehlo()
                server.login(settings.EMAIL_HOST_USER, settings.EMAIL_HOST_PASSWORD)
                server.sendmail(
                    sender, [to],
                    f"Subject: mailtest transcript\r\nFrom: {sender}\r\nTo: {to}\r\n\r\nTranscript test.\r\n",
                )
        except Exception:
            self.stdout.write(self.style.ERROR("\nThe transcript run failed:\n"))
            traceback.print_exc(file=sys.stdout)
        else:
            self.stdout.write(self.style.SUCCESS("\nThe server accepted the transcript message.\n"))

    def send(self, to, purpose):
        """The real path: the same code the admin action uses."""
        message = EmailMultiAlternatives(
            subject="AOG Zimbabwe — mail test",
            body=(
                "If you are reading this, the API can send email.\n\n"
                f"Sent as: {sender_for(purpose)}\n"
                f"Host:    {settings.EMAIL_HOST}:{settings.EMAIL_PORT}\n"
            ),
            from_email=sender_for(purpose),
            to=[to],
            reply_to=reply_to_for(purpose),
            connection=get_connection(fail_silently=False),
        )
        message.attach_alternative(
            "<p>If you are reading this, the API can send email.</p>", "text/html"
        )

        self.stdout.write(f"\nSending to {to} …")
        try:
            delivered = message.send(fail_silently=False)
        except Exception as error:
            self.stdout.write(self.style.ERROR(f"\nRefused: {type(error).__name__}: {error}\n"))
            traceback.print_exc(file=sys.stdout)
            raise CommandError("The mail server rejected the message — see above.")

        if not delivered:
            raise CommandError("The backend reported that nothing was sent.")

        self.stdout.write(
            self.style.SUCCESS(
                f"\nAccepted by {settings.EMAIL_HOST} for delivery to {to}.\n"
            )
        )
        self.stdout.write(
            "If it does not arrive, the message left this server and something\n"
            "downstream has it. Check, in this order:\n"
            "  1. the spam folder\n"
            "  2. cPanel → Email → Track Delivery, which shows the outcome per message\n"
            "  3. SPF/DKIM for aogzim.org.zw — a domain that fails these is often\n"
            "     accepted by the sending server and then dropped by the recipient\n"
        )
