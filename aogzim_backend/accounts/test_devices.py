"""
Remembering a device, so the code is asked once rather than every morning.

The feature is a deliberate weakening of the second factor, so the tests are
mostly about the boundaries of that weakening: the password is still required
every time, and the code comes back the moment anything about the situation
changes. What must never happen is a device token that lets somebody in on its
own, or one that survives a password change.
"""

import datetime
from unittest import mock

from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import AccessToken, LoginChallenge, TrustedDevice, User
from accounts.models import device_fingerprint, device_label
from common.testing import ApiTestCase
from events.test_api import user_with

CHROME = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
CHROME_UPDATED = CHROME.replace("120.0.0.0", "131.0.0.0")
FIREFOX = "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0"
IPHONE = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_2 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.2 Mobile/15E148 Safari/604.1"
)


class FingerprintTests(ApiTestCase):
    def test_a_browser_update_is_the_same_device(self):
        """
        Chrome updates itself every few weeks. Treating that as a new device
        would re-challenge everybody roughly monthly, and a code that arrives
        for no reason people can see is a code they stop reading.
        """
        self.assertEqual(device_fingerprint(CHROME), device_fingerprint(CHROME_UPDATED))

    def test_a_different_browser_is_a_different_device(self):
        self.assertNotEqual(device_fingerprint(CHROME), device_fingerprint(FIREFOX))

    def test_a_different_platform_is_a_different_device(self):
        self.assertNotEqual(device_fingerprint(CHROME), device_fingerprint(IPHONE))

    def test_the_label_is_something_a_person_recognises(self):
        self.assertEqual(device_label(CHROME), "Chrome on Windows")
        self.assertEqual(device_label(FIREFOX), "Firefox on Windows")
        self.assertEqual(device_label(IPHONE), "Safari on iPhone")

    def test_an_edge_agent_is_not_reported_as_chrome(self):
        """Edge and Opera both claim to be Chrome; Chrome claims to be Safari."""
        edge = CHROME + " Edg/120.0.0.0"
        self.assertEqual(device_label(edge), "Edge on Windows")

    def test_an_unknown_agent_does_not_crash(self):
        self.assertEqual(device_label(""), "Unknown device")
        self.assertEqual(device_label("curl/8.4.0"), "Unknown device")


class SignInCase(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.password = "desk-pass-2026"
        self.user = user_with(["events.view"], all_events=True)
        self.user.set_password(self.password)
        self.user.save()

        self.login_url = reverse("accounts:login")
        self.verify_url = reverse("accounts:verify-2fa")

    def login(self, *, device="", agent=CHROME, password=None):
        return self.client.post(
            self.login_url,
            {
                "email": self.user.email,
                "password": password or self.password,
                "device": device,
            },
            format="json",
            HTTP_USER_AGENT=agent,
        )

    def code_from(self, response):
        challenge = LoginChallenge.objects.get(challenge=response.data["challenge"])
        # The code is only ever stored hashed, so read it from the email.
        from django.core import mail

        digits = [
            word
            for word in mail.outbox[-1].body.replace("\n", " ").split()
            if word.isdigit() and len(word) == 6
        ]
        self.assertTrue(digits, "no six-digit code in the email")
        return challenge.challenge, digits[-1]

    def full_sign_in(self, *, remember=True, agent=CHROME):
        """Password, then code. Returns the device token, or ''."""
        first = self.login(agent=agent)
        self.assertIn("challenge", first.data)
        challenge, code = self.code_from(first)

        second = self.client.post(
            self.verify_url,
            {"challenge": challenge, "code": code, "remember_device": remember},
            format="json",
            HTTP_USER_AGENT=agent,
        )
        self.assertEqual(second.status_code, 200)
        return second.data.get("device", "")


@override_settings(TRUSTED_DEVICE_DAYS=30)
class TrustedDeviceTests(SignInCase):
    def test_the_first_sign_in_asks_for_a_code(self):
        response = self.login()
        self.assertIn("challenge", response.data)
        self.assertNotIn("token", response.data)

    def test_the_second_sign_in_on_the_same_device_does_not(self):
        device = self.full_sign_in()
        self.assertTrue(device)

        response = self.login(device=device)
        self.assertIn("token", response.data, "a code was asked for again")
        self.assertNotIn("challenge", response.data)

    def test_the_password_is_still_required(self):
        """The device token decides whether a *code* is needed. Nothing else."""
        device = self.full_sign_in()

        response = self.login(device=device, password="not the password")
        self.assertEqual(response.status_code, 400)
        self.assertNotIn("token", response.data)

    def test_a_device_token_for_another_account_is_refused(self):
        """
        Proof that *a* browser passed the second factor once — for one
        account, not for whichever account the form happens to name.
        """
        device = self.full_sign_in()

        other = User.objects.create_user(
            email="other@aogzim.org.zw", password=self.password, full_name="Other"
        )
        other.is_superuser = True
        other.save()

        response = self.client.post(
            self.login_url,
            {"email": other.email, "password": self.password, "device": device},
            format="json",
            HTTP_USER_AGENT=CHROME,
        )
        self.assertIn("challenge", response.data)

    def test_a_different_browser_is_challenged(self):
        device = self.full_sign_in(agent=CHROME)

        response = self.login(device=device, agent=FIREFOX)
        self.assertIn("challenge", response.data)

    def test_a_replayed_token_burns_it(self):
        """
        The honest reason for a token arriving from a different browser is
        rare; the dishonest one is what the second factor exists for. So the
        token is spent, not merely ignored.
        """
        device = self.full_sign_in(agent=CHROME)
        self.login(device=device, agent=FIREFOX)

        response = self.login(device=device, agent=CHROME)
        self.assertIn("challenge", response.data, "the replayed token still worked")

    def test_a_browser_update_is_not_challenged(self):
        device = self.full_sign_in(agent=CHROME)

        response = self.login(device=device, agent=CHROME_UPDATED)
        self.assertIn("token", response.data)

    def test_declining_to_be_remembered_issues_no_device(self):
        device = self.full_sign_in(remember=False)
        self.assertEqual(device, "")
        self.assertFalse(TrustedDevice.objects.exists())

    def test_an_expired_device_is_challenged(self):
        device = self.full_sign_in()
        TrustedDevice.objects.update(expires_at=timezone.now() - datetime.timedelta(days=1))

        self.assertIn("challenge", self.login(device=device).data)

    def test_using_it_pushes_the_expiry_out(self):
        """
        "Trusted for thirty days" has to mean thirty days since you last
        signed in, or a daily user is re-challenged monthly for no reason.
        """
        device = self.full_sign_in()
        row = TrustedDevice.objects.get()
        TrustedDevice.objects.update(expires_at=timezone.now() + datetime.timedelta(days=2))

        self.login(device=device)
        row.refresh_from_db()
        self.assertGreater(row.expires_at, timezone.now() + datetime.timedelta(days=29))
        self.assertIsNotNone(row.last_used_at)

    def test_rubbish_in_the_device_field_is_just_a_challenge(self):
        for value in ["", "   ", "not-a-token", "a" * 64]:
            with self.subTest(value=value):
                self.assertIn("challenge", self.login(device=value).data)

    @override_settings(TRUSTED_DEVICE_DAYS=0)
    def test_zero_days_turns_the_whole_thing_off(self):
        device = self.full_sign_in()
        self.assertEqual(device, "", "a device was trusted with the feature off")

    def test_a_disabled_account_is_refused_even_on_a_trusted_device(self):
        device = self.full_sign_in()
        self.user.is_active = False
        self.user.save()

        response = self.login(device=device)
        self.assertEqual(response.status_code, 400)


@override_settings(TRUSTED_DEVICE_DAYS=30)
class ForgettingTests(SignInCase):
    def test_a_new_password_un_trusts_every_device(self):
        """
        A changed password is the one signal that reliably means somebody else
        may have had the account. Every browser earns the code again.
        """
        device = self.full_sign_in()

        self.user.set_password("a brand new password")
        self.user.save()

        self.assertIn(
            "challenge",
            self.login(device=device, password="a brand new password").data,
        )

    def test_signing_out_here_leaves_the_device_trusted(self):
        """
        Signing out ends a session. It does not mean "this laptop is
        suspicious again" — that is what the other button is for.
        """
        device = self.full_sign_in()
        signed_in = self.login(device=device)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {signed_in.data['token']}")

        self.client.post(reverse("accounts:logout"), {}, format="json")
        self.client.credentials()

        self.assertIn("token", self.login(device=device).data)

    def test_signing_out_everywhere_un_trusts_every_device(self):
        device = self.full_sign_in()
        signed_in = self.login(device=device)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {signed_in.data['token']}")

        self.client.post(reverse("accounts:logout-everywhere"), {}, format="json")
        self.client.credentials()

        self.assertIn("challenge", self.login(device=device).data)
        self.assertFalse(TrustedDevice.objects.filter(revoked_at__isnull=True).exists())
        self.assertFalse(AccessToken.objects.filter(revoked_at__isnull=True).exists())

    def test_an_ordinary_save_does_not_un_trust_anything(self):
        """
        `last_login` is written on every single sign-in. If that counted as a
        password change, no device would ever stay trusted.
        """
        device = self.full_sign_in()

        self.user.full_name = "Renamed Person"
        self.user.save()
        self.user.last_login = timezone.now()
        self.user.save(update_fields=["last_login"])

        self.assertIn("token", self.login(device=device).data)


@override_settings(TRUSTED_DEVICE_DAYS=30)
class AuditTests(SignInCase):
    def test_trusting_a_device_is_recorded(self):
        from audit.models import AuditLog

        self.full_sign_in()
        entry = AuditLog.objects.filter(action="auth.trust_device").first()
        self.assertIsNotNone(entry)
        self.assertIn("Chrome on Windows", entry.summary)

    def test_signing_in_on_a_trusted_device_says_so(self):
        from audit.models import AuditLog

        device = self.full_sign_in()
        self.login(device=device)

        summaries = list(
            AuditLog.objects.filter(action="auth.sign_in").values_list("summary", flat=True)
        )
        self.assertTrue(
            any("trusted device" in summary for summary in summaries),
            f"no trusted-device sign-in recorded in {summaries}",
        )


class MailIsNotSentTwiceTests(SignInCase):
    @override_settings(TRUSTED_DEVICE_DAYS=30)
    def test_a_trusted_sign_in_emails_nothing(self):
        """The whole point: no code email on a device already known."""
        device = self.full_sign_in()

        with mock.patch("accounts.views.send_code") as send:
            self.login(device=device)

        send.assert_not_called()
