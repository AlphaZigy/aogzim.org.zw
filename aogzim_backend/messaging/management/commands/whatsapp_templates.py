"""
Lists the WhatsApp content templates on the Twilio account, with their text.

The point is to see what a template actually says before pointing
TWILIO_CONTENT_SID at it. Twilio creates three sample templates on every new
account — customer_care_greeting_template and friends — and they are approved,
so they send. What they send is Twilio's generic customer-service wording, not
your invitation, and the recipient is none the wiser.

    python manage.py whatsapp_templates
    python manage.py whatsapp_templates --sid HX54a06f...
"""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from common.console import use_utf8
from messaging.whatsapp import is_configured, variable_mismatch

# The samples Twilio ships with a new account, so they can be called out.
TWILIO_SAMPLES = {
    "customer_care_greeting_template",
    "customer_care_help_center_template",
    "customer_support_routing_template",
    "appointment_reminder_template",
    "order_notification_template",
    "verification_code_template",
    "flight_confirmation_template",
}


class Command(BaseCommand):
    help = "Show the WhatsApp content templates on this Twilio account"

    def add_arguments(self, parser):
        parser.add_argument("--sid", help="Show one template in full.")

    def handle(self, *args, **options):
        use_utf8(self.stdout, self.stderr)

        if not is_configured():
            raise CommandError(
                "Twilio is not configured. Set TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN "
                "and TWILIO_WHATSAPP_FROM in .env."
            )

        from twilio.rest import Client

        client = Client(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN)

        try:
            contents = (
                [client.content.v1.contents(options["sid"]).fetch()]
                if options["sid"]
                else list(client.content.v1.contents.list(limit=50))
            )
        except Exception as error:  # noqa: BLE001 - reported, not raised
            raise CommandError(f"Could not read the templates: {error}") from error

        if not contents:
            self.stdout.write("No content templates on this account.")
            return

        in_use = settings.TWILIO_CONTENT_SID
        self.stdout.write("")

        for content in contents:
            name = getattr(content, "friendly_name", "") or "(unnamed)"
            sid = getattr(content, "sid", "")

            marker = ""
            if sid and sid == in_use:
                marker = self.style.SUCCESS("   <- TWILIO_CONTENT_SID points here")

            self.stdout.write(f"{name}{marker}")
            self.stdout.write(f"  {sid}   {getattr(content, 'language', '')}")

            if name in TWILIO_SAMPLES:
                self.stdout.write(
                    self.style.WARNING(
                        "  A Twilio sample template. Approved, so it will send — but it "
                        "carries\n  Twilio's own wording, not yours."
                    )
                )

            self.write_body(content)
            if sid and sid == in_use:
                self.check_variables(content)
            self.stdout.write("")

        advice = [
            "Set TWILIO_CONTENT_SID to the template you want, and",
            "TWILIO_CONTENT_VARIABLES to match the placeholders it declares:",
            "",
            '  text template   {"1": "name", "2": "play_url"}   link in the body',
            '  card template   {"1": "name"}                    link in the button',
            "",
            "The first placeholder is filled with the tester's first name, the",
            "second with the Play link. Rerun this command afterwards; it checks",
            "that the two agree.",
        ]
        self.stdout.write("\n".join(advice) + "\n")

    def check_variables(self, content):
        """
        Warns when the configured mapping does not match the template.

        This is Twilio error 63015, and it surfaces only at send time — after
        the admin has already reported the message as queued.
        """
        import json

        try:
            configured = json.loads(settings.TWILIO_CONTENT_VARIABLES or "{}")
        except ValueError:
            self.stdout.write(self.style.ERROR("  TWILIO_CONTENT_VARIABLES is not valid JSON."))
            return

        declared = getattr(content, "variables", None) or {}
        problem = variable_mismatch(declared.keys(), configured.keys())

        if problem:
            self.stdout.write(self.style.ERROR(f"  MISMATCH: {problem}"))
            wanted = {str(k): "name" if str(k) == "1" else "play_url" for k in declared}
            self.stdout.write(
                "  Set TWILIO_CONTENT_VARIABLES="
                + (json.dumps(wanted) if wanted else "{}")
                + " and restart."
            )
        else:
            self.stdout.write(self.style.SUCCESS("  Variables match what this project sends."))

    def write_body(self, content):
        """
        Prints whatever body the template carries.

        The shape differs by template type — text, call-to-action, catalog —
        so this reaches for the common ones rather than assuming.
        """
        types = getattr(content, "types", None) or {}
        if not isinstance(types, dict):
            return

        for type_name, payload in types.items():
            if not isinstance(payload, dict):
                continue
            body = payload.get("body")
            self.stdout.write(f"  type: {type_name.replace('twilio/', '')}")
            if body:
                for line in str(body).splitlines():
                    self.stdout.write(f"    {line}")

        variables = getattr(content, "variables", None)
        if variables:
            self.stdout.write(f"  variables: {variables}")
