"""
Inviting a tester automatically, the moment they sign up.

The risks worth writing tests about are not "does it send" — they are the four
ways an automatic sender embarrasses you:

* it emails somebody twice, or twenty times, because a sweep runs on cron;
* it sends a Play opt-in link to an address Play cannot accept;
* a dead mail server or a missing Twilio key turns a working signup into a 500;
* it marks somebody invited when nothing actually went out, so they wait for
  a message that will never arrive and nobody notices.
"""

from unittest import mock

from django.core import mail
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from common.testing import ApiTestCase
from hymnal.invites import invite, pending
from hymnal.models import TesterSignup

# WhatsApp is not configured in the suite, so every send would fail for that
# one reason and tell us nothing. Patched at the point the hymnal app calls it.
SEND_WHATSAPP = "messaging.whatsapp.send_whatsapp"


def a_tester(**extra):
    fields = {
        "full_name": "Tendai Moyo",
        "email": "tendai@gmail.com",
        "phone": "+263771234567",
    }
    fields.update(extra)
    return TesterSignup.objects.create(**fields)


@override_settings(AUTO_INVITE_TESTERS=True)
class InviteTests(ApiTestCase):
    def test_it_sends_both_and_stamps_both(self):
        signup = a_tester()

        with mock.patch(SEND_WHATSAPP, return_value="SM1") as whatsapp:
            outcome = invite(signup)

        self.assertTrue(outcome.emailed)
        self.assertTrue(outcome.messaged)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["tendai@gmail.com"])
        whatsapp.assert_called_once()

        signup.refresh_from_db()
        self.assertIsNotNone(signup.invited_at)
        self.assertIsNotNone(signup.whatsapp_invited_at)
        self.assertEqual(signup.status, TesterSignup.Status.INVITED)

    def test_the_message_carries_the_play_link(self):
        with mock.patch(SEND_WHATSAPP, return_value="SM1") as whatsapp:
            invite(a_tester())

        body = whatsapp.call_args.args[1]
        self.assertIn("play.google.com", body)
        self.assertIn("play.google.com", mail.outbox[0].body)
        self.assertIn("Tendai", mail.outbox[0].body, "the email opens with a first name")

    def test_a_second_run_sends_nothing(self):
        """A cron sweep every fifteen minutes must not be a mailing list."""
        signup = a_tester()
        with mock.patch(SEND_WHATSAPP, return_value="SM1"):
            invite(signup)
            outcome = invite(signup)

        self.assertFalse(outcome.emailed)
        self.assertFalse(outcome.messaged)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("already emailed", outcome.skipped)
        self.assertIn("already messaged", outcome.skipped)

    def test_resend_overrides_the_stamps(self):
        signup = a_tester()
        with mock.patch(SEND_WHATSAPP, return_value="SM1"):
            invite(signup)
            outcome = invite(signup, resend=True)

        self.assertTrue(outcome.emailed)
        self.assertEqual(len(mail.outbox), 2)

    def test_a_non_google_address_is_not_emailed(self):
        """
        Play closed testing can only add a Google account. An opt-in link that
        refuses them is worse than no link: they conclude the app is broken.
        """
        signup = a_tester(email="tendai@yahoo.com")

        with mock.patch(SEND_WHATSAPP, return_value="SM1"):
            outcome = invite(signup)

        self.assertFalse(outcome.emailed)
        self.assertEqual(mail.outbox, [])
        self.assertIn("not a Google address, so Play cannot invite it", outcome.skipped)

        signup.refresh_from_db()
        self.assertIsNone(signup.invited_at)

    def test_no_phone_means_no_whatsapp_and_no_stamp(self):
        signup = a_tester(phone="")

        with mock.patch(SEND_WHATSAPP) as whatsapp:
            outcome = invite(signup)

        whatsapp.assert_not_called()
        self.assertFalse(outcome.messaged)
        self.assertIn("no phone number given", outcome.skipped)

        signup.refresh_from_db()
        self.assertIsNotNone(signup.invited_at, "the email should still have gone")
        self.assertIsNone(signup.whatsapp_invited_at)

    def test_a_failed_channel_is_not_stamped(self):
        """
        The stamp is "this went out", not "we tried". Anything else leaves a
        tester waiting for a message that was never sent, in a queue that looks
        empty.
        """
        signup = a_tester()

        with mock.patch(SEND_WHATSAPP, side_effect=RuntimeError("Twilio said no")):
            outcome = invite(signup)

        self.assertTrue(outcome.emailed)
        self.assertFalse(outcome.messaged)
        self.assertEqual([channel for channel, _ in outcome.failures], ["whatsapp"])

        signup.refresh_from_db()
        self.assertIsNotNone(signup.invited_at)
        self.assertIsNone(signup.whatsapp_invited_at)

    def test_a_dead_mail_server_does_not_stop_the_whatsapp(self):
        signup = a_tester()

        with mock.patch(
            "hymnal.emails.get_connection", side_effect=OSError("connection refused")
        ), mock.patch(SEND_WHATSAPP, return_value="SM1"):
            outcome = invite(signup)

        self.assertFalse(outcome.emailed)
        self.assertTrue(outcome.messaged)

        signup.refresh_from_db()
        self.assertIsNone(signup.invited_at)
        self.assertIsNotNone(signup.whatsapp_invited_at)
        self.assertEqual(
            signup.status,
            TesterSignup.Status.INVITED,
            "one channel landing still means they were invited",
        )

    def test_a_status_set_by_hand_is_not_overwritten(self):
        signup = a_tester(status=TesterSignup.Status.JOINED)

        with mock.patch(SEND_WHATSAPP, return_value="SM1"):
            invite(signup, resend=True)

        signup.refresh_from_db()
        self.assertEqual(signup.status, TesterSignup.Status.JOINED)


@override_settings(AUTO_INVITE_TESTERS=True)
class SignupTests(ApiTestCase):
    """The form itself. `BACKGROUND_TASKS_INLINE` is on under `manage.py test`."""

    def setUp(self):
        super().setUp()
        self.url = reverse("hymnal:tester-signup")
        self.payload = {
            "full_name": "Rutendo Chikafu",
            "email": "Rutendo@Gmail.com",
            "phone": "0771234567",
        }

    def post(self, **extra):
        """
        Submit the form, and run what the request deferred.

        `TestCase` wraps each test in a transaction it rolls back, so
        `transaction.on_commit` callbacks are captured and never fire. In
        production there is no wrapping transaction — `ATOMIC_REQUESTS` is off
        — so the callback runs the moment it is registered. This is the
        standard way to exercise that path rather than route around it.
        """
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(self.url, {**self.payload, **extra}, format="json")

    def invitations(self):
        """Messages addressed to the tester. Staff notices are not invitations."""
        return len([m for m in mail.outbox if "rutendo@gmail.com" in m.to])

    def test_signing_up_sends_the_invitation_there_and_then(self):
        with mock.patch(SEND_WHATSAPP, return_value="SM1") as whatsapp:
            response = self.post()

        self.assertEqual(response.status_code, 201)
        self.assertEqual(self.invitations(), 1)
        whatsapp.assert_called_once()

        signup = TesterSignup.objects.get(email="rutendo@gmail.com")
        self.assertIsNotNone(signup.invited_at)
        self.assertIsNotNone(signup.whatsapp_invited_at)

    def test_signing_up_twice_does_not_invite_twice(self):
        with mock.patch(SEND_WHATSAPP, return_value="SM1") as whatsapp:
            self.post()
            self.post()

        self.assertEqual(whatsapp.call_count, 1)
        self.assertEqual(self.invitations(), 1, "the second signup invited them again")

    def test_a_broken_sender_still_returns_a_created_signup(self):
        """
        The whole point of deferring: the tester's form worked, and they must
        be told so, whatever the mail server is doing.
        """
        with mock.patch(
            "hymnal.invites.send_invitations", side_effect=RuntimeError("boom")
        ), mock.patch(SEND_WHATSAPP, return_value="SM1"):
            response = self.post()

        self.assertEqual(response.status_code, 201)
        self.assertTrue(TesterSignup.objects.filter(email="rutendo@gmail.com").exists())

    @override_settings(AUTO_INVITE_TESTERS=False)
    def test_the_switch_turns_it_off(self):
        with mock.patch(SEND_WHATSAPP) as whatsapp:
            self.post()

        whatsapp.assert_not_called()
        signup = TesterSignup.objects.get(email="rutendo@gmail.com")
        self.assertIsNone(signup.invited_at)
        self.assertEqual(signup.status, TesterSignup.Status.PENDING)


class PendingTests(ApiTestCase):
    def test_it_finds_the_half_sent(self):
        both = a_tester(email="both@gmail.com")
        both.invited_at = timezone.now()
        both.whatsapp_invited_at = timezone.now()
        both.save()

        half = a_tester(email="half@gmail.com")
        half.invited_at = timezone.now()
        half.save()

        neither = a_tester(email="neither@gmail.com")
        no_phone = a_tester(email="nophone@gmail.com", phone="")
        no_phone.invited_at = timezone.now()
        no_phone.save()

        not_google = a_tester(email="someone@yahoo.com")

        waiting = set(pending().values_list("email", flat=True))
        self.assertEqual(waiting, {"half@gmail.com", "neither@gmail.com"})
        self.assertNotIn(both.email, waiting)
        self.assertNotIn(no_phone.email, waiting, "nothing left to send them")
        self.assertNotIn(not_google.email, waiting, "Play cannot invite them")
