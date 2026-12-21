import re
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.test import SimpleTestCase, override_settings
from django.urls import reverse
from rest_framework.throttling import ScopedRateThrottle

from common.mail import sender_for
from common.phone import InvalidPhone, normalise_phone
from common.testing import ApiTestCase


class NormalisePhoneTests(SimpleTestCase):
    def test_zimbabwean_formats_collapse_to_one(self):
        """The formats one person types on different days must not differ."""
        for typed in [
            "0771234567",
            "+263771234567",
            "263771234567",
            "077 123 4567",
            "+263 77 123 4567",
            "00263771234567",
            "771234567",
            "(077) 123-4567",
        ]:
            with self.subTest(typed=typed):
                self.assertEqual(normalise_phone(typed), "+263771234567")

    def test_foreign_numbers_keep_their_own_country_code(self):
        self.assertEqual(normalise_phone("+27 82 555 1234"), "+27825551234")

    def test_landline(self):
        self.assertEqual(normalise_phone("+263 4 290 7532"), "+26342907532")

    def test_rejects_what_cannot_be_dialled(self):
        for typed in ["", "   ", "abc", "12345", None]:
            with self.subTest(typed=typed):
                with self.assertRaises(InvalidPhone):
                    normalise_phone(typed)


class ThrottleTests(ApiTestCase):
    """The public write endpoints are unauthenticated, so the rate limit is
    the only thing standing between a script and the database."""

    def test_a_burst_of_submissions_is_cut_off(self):
        # The rate is patched on the throttle class, not through settings:
        # SimpleRateThrottle binds THROTTLE_RATES as a class attribute at
        # import time, so override_settings never reaches it.
        url = reverse("hymnal:tester-signup")
        with patch.dict(ScopedRateThrottle.THROTTLE_RATES, {"submit": "3/hour"}):
            codes = [
                self.client.post(
                    url, {"full_name": f"Person {n}", "email": f"p{n}@gmail.com"}, format="json"
                ).status_code
                for n in range(5)
            ]
        self.assertEqual(codes[:3], [201, 201, 201])
        self.assertEqual(codes[3:], [429, 429])


class SenderPurposeTests(SimpleTestCase):
    """Each kind of message can come from the mailbox that handles it."""

    @override_settings(
        DEFAULT_FROM_EMAIL="info@aogzim.org.zw",
        EMAIL_SENDERS={
            "invitation": "support@aogzim.org.zw",
            "security": "",
            "notification": "info@aogzim.org.zw",
        },
        EMAIL_REPLY_TO={},
    )
    def test_each_purpose_resolves_to_its_own_address(self):
        self.assertEqual(sender_for("invitation"), "support@aogzim.org.zw")
        self.assertEqual(sender_for("notification"), "info@aogzim.org.zw")

    @override_settings(
        DEFAULT_FROM_EMAIL="info@aogzim.org.zw",
        EMAIL_SENDERS={"security": ""},
        EMAIL_REPLY_TO={},
    )
    def test_an_unset_or_unknown_purpose_falls_back(self):
        # An unconfigured purpose must not stop a message going out.
        self.assertEqual(sender_for("security"), "info@aogzim.org.zw")
        self.assertEqual(sender_for("something-nobody-has-written-yet"), "info@aogzim.org.zw")


class EnvTemplateTests(SimpleTestCase):
    """
    The .env*.example files are templates, and unlike .env they are not
    gitignored — they go into the repository and into the deployment archive.
    A password typed into one leaks with them.
    """

    SECRET_KEYS = ("PASSWORD", "SECRET_KEY", "TOKEN", "API_KEY")

    # Values that are obviously an instruction rather than a credential.
    PLACEHOLDERS = {"", "change-me", "changeme", "replace-me", "xxx", "password"}

    # A credential embedded in a connection string, which no key name reveals:
    #   mysql://user:hunter2@localhost/db
    URL_CREDENTIAL = re.compile(r"://[^:/@\s]+:([^@/\s]+)@")

    def filled_secrets(self, path):
        found = []
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            value = value.strip()

            embedded = self.URL_CREDENTIAL.search(value)
            if embedded and embedded.group(1).lower() not in self.PLACEHOLDERS:
                found.append(f"{path.name}:{number} {key} (password inside the URL)")
                continue

            if not any(marker in key.upper() for marker in self.SECRET_KEYS):
                continue
            if value.lower() in self.PLACEHOLDERS:
                continue
            # A bare number is a duration or a port. AUTH_TOKEN_HOURS=12 carries
            # the word TOKEN and is not a credential; nothing secret in this
            # project is an integer.
            if value.isdigit():
                continue
            found.append(f"{path.name}:{number} {key}")
        return found

    def test_a_password_inside_a_connection_url_is_caught(self):
        """
        The one secret no key name reveals. DATABASE_URL does not contain the
        word PASSWORD, but it does contain the password.
        """
        import tempfile

        with tempfile.TemporaryDirectory() as folder:
            template = Path(folder) / ".env.bad.example"
            template.write_text(
                "DATABASE_URL=mysql://user:hunter2@localhost/db", encoding="utf-8"
            )
            self.assertEqual(len(self.filled_secrets(template)), 1)

            template.write_text(
                "DATABASE_URL=mysql://user:PASSWORD@localhost/db", encoding="utf-8"
            )
            self.assertEqual(self.filled_secrets(template), [])

    def test_a_duration_is_not_mistaken_for_a_credential(self):
        import tempfile

        with tempfile.TemporaryDirectory() as folder:
            template = Path(folder) / ".env.ok.example"
            template.write_text("AUTH_TOKEN_HOURS=12", encoding="utf-8")
            self.assertEqual(self.filled_secrets(template), [])

            template.write_text("TWILIO_AUTH_TOKEN=abc123def", encoding="utf-8")
            self.assertEqual(len(self.filled_secrets(template)), 1)

    def test_no_template_carries_a_real_secret(self):
        root = Path(settings.BASE_DIR)
        templates = sorted(root.glob(".env*.example"))
        self.assertTrue(templates, "no .env templates found to check")

        offenders = [item for path in templates for item in self.filled_secrets(path)]
        self.assertEqual(
            offenders,
            [],
            "a secret is filled in inside a committed template; blank it and put "
            "the real value only in .env:\n  " + "\n  ".join(offenders),
        )

    def test_the_production_template_actually_enables_email(self):
        """It describes the live site, where invitations have to be delivered."""
        production = Path(settings.BASE_DIR) / ".env.production.example"
        self.assertIn("EMAIL_ENABLED=True", production.read_text(encoding="utf-8"))
