import io
import re
import sqlite3
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from smtplib import SMTPException
from unittest.mock import patch

from django.conf import settings
from django.core import mail
from django.core.mail import EmailMultiAlternatives
from django.core.management import call_command
from django.test import override_settings

from django.urls import reverse
from common.testing import AdminTestCase, ApiTestCase

from hymnal.models import Correction, Hymn, TesterSignup, Verse


def make_hymn(number="60", title="Abatwana", collection="aog-hymnal"):
    hymn = Hymn.objects.create(
        song_id=f"{collection}:{number}",
        collection=collection,
        number=number,
        number_sort=int(number),
        title=title,
        language="zu",
    )
    Verse.objects.create(hymn=hymn, ordinal=1, kind="verse", label="1", body="Abatwana abenkosi\nKabanazo izingozi,")
    Verse.objects.create(hymn=hymn, ordinal=2, kind="verse", label="2", body="Oyinkosi yaphezulu\nUbuthanda he, khakulu;")
    return hymn


class TesterSignupTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.url = reverse("hymnal:tester-signup")

    def test_signup_stores_the_address_lowercased(self):
        response = self.client.post(
            self.url,
            {"full_name": "Tendai Moyo", "email": "Tendai.Moyo@Gmail.COM", "phone": "0771234567"},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        signup = TesterSignup.objects.get()
        self.assertEqual(signup.email, "tendai.moyo@gmail.com")
        self.assertEqual(signup.phone, "+263771234567")
        self.assertTrue(signup.is_gmail)

    def test_signing_up_twice_updates_rather_than_duplicating(self):
        """Someone unsure the first one worked must not be shown an error."""
        self.client.post(self.url, {"full_name": "Tendai", "email": "t@gmail.com"}, format="json")
        response = self.client.post(
            self.url, {"full_name": "Tendai Moyo", "email": "T@Gmail.com", "phone": "0771234567"}, format="json"
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(TesterSignup.objects.count(), 1)
        self.assertEqual(TesterSignup.objects.get().full_name, "Tendai Moyo")

    def test_non_google_address_is_accepted_but_flagged(self):
        response = self.client.post(
            self.url, {"full_name": "Rudo", "email": "rudo@yahoo.com"}, format="json"
        )
        self.assertEqual(response.status_code, 201)
        self.assertFalse(response.data["is_gmail"])
        self.assertIn("Google account", response.data["warning"])

    def test_honeypot_rejects(self):
        response = self.client.post(
            self.url, {"full_name": "Bot", "email": "bot@gmail.com", "website": "http://spam"}, format="json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(TesterSignup.objects.exists())


class HymnApiTests(ApiTestCase):
    @classmethod
    def setUpTestData(cls):
        cls.hymn = make_hymn()
        make_hymn(number="1", title="Africa Back To God", collection="mission-songs")

    def test_list_returns_every_hymn_with_its_verse_count(self):
        response = self.client.get(reverse("hymnal:hymn-list"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 2)
        self.assertEqual(response.data[0]["verse_count"], 2)

    def test_list_can_be_filtered_to_one_collection(self):
        response = self.client.get(reverse("hymnal:hymn-list"), {"collection": "mission-songs"})
        self.assertEqual([row["collection"] for row in response.data], ["mission-songs"])

    def test_detail_is_addressed_by_collection_and_number(self):
        """Number alone is ambiguous — the mission songs start again at 1."""
        response = self.client.get(
            reverse("hymnal:hymn-detail", kwargs={"collection": "mission-songs", "number": "1"})
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["title"], "Africa Back To God")

    def test_unknown_hymn_is_404(self):
        response = self.client.get(
            reverse("hymnal:hymn-detail", kwargs={"collection": "aog-hymnal", "number": "9999"})
        )
        self.assertEqual(response.status_code, 404)


class CorrectionTests(ApiTestCase):
    @classmethod
    def setUpTestData(cls):
        cls.hymn = make_hymn()

    def setUp(self):
        super().setUp()
        self.url = reverse("hymnal:correction-create")

    def payload(self, **overrides):
        return {
            "hymn": self.hymn.pk,
            "verse_ordinal": 2,
            "kind": "typo",
            "proposed_body": "Oyinkosi yaphezulu\nUbuthando lakhe khulu;",
            "submitter_name": "Sipho Dube",
            **overrides,
        }

    def test_a_verse_edit_snapshots_the_wording_it_was_written_against(self):
        response = self.client.post(self.url, self.payload(), format="json")
        self.assertEqual(response.status_code, 201)
        correction = Correction.objects.get()
        self.assertEqual(correction.original_body, self.hymn.verses.get(ordinal=2).body)
        self.assertTrue(correction.changes_text)

    def test_snapshot_survives_the_hymn_being_reimported(self):
        self.client.post(self.url, self.payload(), format="json")
        correction = Correction.objects.get()
        Verse.objects.filter(hymn=self.hymn, ordinal=2).update(body="something else entirely")
        correction.refresh_from_db()
        self.assertIn("Ubuthanda he", correction.original_body)

    def test_text_identical_to_the_current_wording_is_rejected(self):
        response = self.client.post(
            self.url, self.payload(proposed_body=self.hymn.verses.get(ordinal=2).body), format="json"
        )
        self.assertEqual(response.status_code, 400)

    def test_a_report_with_neither_text_nor_note_is_rejected(self):
        response = self.client.post(
            self.url, self.payload(proposed_body="", verse_ordinal=None), format="json"
        )
        self.assertEqual(response.status_code, 400)

    def test_a_note_about_the_whole_hymn_needs_no_verse(self):
        response = self.client.post(
            self.url,
            self.payload(verse_ordinal=None, proposed_body="", kind="missing_verse", note="Verse 7 is missing."),
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertIsNone(Correction.objects.get().verse)

    def test_a_verse_the_hymn_does_not_have_is_rejected(self):
        response = self.client.post(self.url, self.payload(verse_ordinal=99), format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("verse_ordinal", response.data)

    def test_honeypot_rejects(self):
        response = self.client.post(self.url, self.payload(website="spam"), format="json")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Correction.objects.exists())


HYMNAL_DB = Path(settings.HYMNAL_DB_PATH)


@unittest.skipUnless(HYMNAL_DB.exists(), f"no built hymnal at {HYMNAL_DB}")
class ImportHymnsTests(ApiTestCase):
    """
    The integration point with the hymns app.

    These run against the real hymnal.db so a change to the app's content
    pipeline shows up here rather than in production.
    """

    def source_counts(self):
        connection = sqlite3.connect(f"file:{HYMNAL_DB}?mode=ro", uri=True)
        try:
            return (
                connection.execute("SELECT count(*) FROM songs").fetchone()[0],
                connection.execute("SELECT count(*) FROM verses").fetchone()[0],
            )
        finally:
            connection.close()

    def test_import_mirrors_the_built_database_exactly(self):
        call_command("import_hymns", verbosity=0)
        songs, verses = self.source_counts()
        self.assertEqual(Hymn.objects.count(), songs)
        self.assertEqual(Verse.objects.count(), verses)

    def test_verse_text_survives_byte_for_byte(self):
        call_command("import_hymns", verbosity=0)
        connection = sqlite3.connect(f"file:{HYMNAL_DB}?mode=ro", uri=True)
        try:
            rows = connection.execute("SELECT song_id, ordinal, body FROM verses").fetchall()
        finally:
            connection.close()
        mirrored = {(v.hymn_id, v.ordinal): v.body for v in Verse.objects.all()}
        differing = [key for key in rows if mirrored[(key[0], key[1])] != key[2]]
        self.assertEqual(differing, [])

    def test_running_it_twice_changes_nothing(self):
        call_command("import_hymns", verbosity=0)
        before = list(Verse.objects.values_list("hymn_id", "ordinal", "body").order_by("hymn_id", "ordinal"))
        call_command("import_hymns", verbosity=0)
        after = list(Verse.objects.values_list("hymn_id", "ordinal", "body").order_by("hymn_id", "ordinal"))
        self.assertEqual(before, after)

    def test_a_hymn_that_leaves_the_source_is_removed(self):
        call_command("import_hymns", verbosity=0)
        Hymn.objects.create(
            song_id="aog-hymnal:9999", collection="aog-hymnal", number="9999",
            number_sort=9999, title="Retired hymn", language="zu",
        )
        call_command("import_hymns", verbosity=0)
        self.assertFalse(Hymn.objects.filter(song_id="aog-hymnal:9999").exists())


class InvitationEmailTests(ApiTestCase):
    """The message itself: personalised, complete, and dual-format."""

    def setUp(self):
        super().setUp()
        self.signup = TesterSignup.objects.create(
            full_name="Tendai Moyo", email="tendai.moyo@gmail.com", phone="+263771234567"
        )

    def test_it_greets_by_first_name(self):
        from hymnal.emails import render_invitation

        text, html = render_invitation(self.signup)
        self.assertIn("Dear Tendai,", text)
        self.assertIn("Dear Tendai,", html)
        # not the full name — "Dear Tendai Moyo" reads like a bank
        self.assertNotIn("Dear Tendai Moyo", html)

    def test_a_blank_name_still_produces_a_greeting(self):
        from hymnal.emails import tester_name

        self.signup.full_name = "   "
        self.assertEqual(tester_name(self.signup), "Tester")

    def test_it_carries_the_play_link_in_both_halves(self):
        from hymnal.emails import render_invitation

        text, html = render_invitation(self.signup)
        for body in (text, html):
            self.assertIn(settings.PLAY_TESTING_URL, body)

    def test_the_html_relies_on_nothing_gmail_strips(self):
        """
        No <style> block, no classes, no external stylesheet — Gmail drops all
        three in some clients, so anything defined there is a rule some readers
        never receive.
        """
        from hymnal.emails import render_invitation

        _, html = render_invitation(self.signup)
        self.assertNotIn("<style", html.lower())
        self.assertNotIn("class=", html.lower())
        self.assertNotIn("<script", html.lower())
        self.assertNotIn("@media", html)
        self.assertNotIn("<link", html.lower())

    def test_it_is_sent_as_both_text_and_html(self):
        from hymnal.emails import send_invitations

        sent, failures = send_invitations([self.signup])
        self.assertEqual((len(sent), len(failures)), (1, 0))
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ["tendai.moyo@gmail.com"])
        self.assertIn("AOG Hymns App", message.subject)
        self.assertEqual([kind for _, kind in message.alternatives], ["text/html"])
        self.assertIn("Dear Tendai,", message.body)

    @override_settings(
        EMAIL_SENDERS={"invitation": "support@aogzim.org.zw"},
        EMAIL_REPLY_TO={"invitation": ""},
    )
    def test_it_is_sent_from_the_address_configured_for_invitations(self):
        from hymnal.emails import send_invitations

        send_invitations([self.signup])
        self.assertEqual(mail.outbox[0].from_email, "support@aogzim.org.zw")

    @override_settings(EMAIL_SENDERS={}, EMAIL_REPLY_TO={})
    def test_an_unset_purpose_falls_back_rather_than_failing(self):
        from hymnal.emails import send_invitations

        send_invitations([self.signup])
        self.assertEqual(mail.outbox[0].from_email, settings.DEFAULT_FROM_EMAIL)

    @override_settings(
        EMAIL_SENDERS={"invitation": "no-reply@aogzim.org.zw"},
        EMAIL_REPLY_TO={"invitation": "support@aogzim.org.zw"},
    )
    def test_a_reply_to_is_set_when_it_differs_from_the_sender(self):
        from hymnal.emails import send_invitations

        send_invitations([self.signup])
        self.assertEqual(mail.outbox[0].reply_to, ["support@aogzim.org.zw"])

    @override_settings(
        EMAIL_SENDERS={"invitation": "support@aogzim.org.zw"},
        EMAIL_REPLY_TO={"invitation": "support@aogzim.org.zw"},
    )
    def test_a_reply_to_identical_to_the_sender_is_left_off(self):
        """Some clients show it to the reader; repeating the From adds noise."""
        from hymnal.emails import send_invitations

        send_invitations([self.signup])
        self.assertEqual(mail.outbox[0].reply_to, [])

    def test_one_bad_address_does_not_stop_the_rest(self):
        """A failure has to be reported, not swallowed, and must not block others."""
        from hymnal import emails

        good = TesterSignup.objects.create(full_name="Rudo", email="rudo@gmail.com")

        real_send = EmailMultiAlternatives.send

        def flaky(self, *args, **kwargs):
            if self.to == ["tendai.moyo@gmail.com"]:
                raise SMTPException("mailbox unavailable")
            return real_send(self, *args, **kwargs)

        # assertLogs both keeps the expected traceback out of the test output
        # and checks the failure is actually recorded rather than swallowed.
        with patch.object(EmailMultiAlternatives, "send", flaky):
            with self.assertLogs("hymnal.emails", level="ERROR") as logged:
                sent, failures = emails.send_invitations([self.signup, good])

        self.assertTrue(any("tendai.moyo@gmail.com" in line for line in logged.output))

        self.assertEqual([s.email for s in sent], ["rudo@gmail.com"])
        self.assertEqual([s.email for s, _ in failures], ["tendai.moyo@gmail.com"])
        self.assertIn("mailbox unavailable", failures[0][1])


class InvitationActionTests(AdminTestCase):
    """The admin action: who gets one, who does not, and what is recorded."""

    def setUp(self):
        super().setUp()
        self.url = reverse("admin:hymnal_testersignup_changelist")

    def make(self, **kwargs):
        return TesterSignup.objects.create(**{"full_name": "A Tester", **kwargs})

    def run_action(self, action, signups):
        return self.client.post(
            self.url,
            {"action": action, "_selected_action": [str(s.pk) for s in signups]},
            follow=True,
        )

    def messages_from(self, response):
        return [m.message for m in response.context["messages"]]

    def test_sending_records_when_and_marks_them_invited(self):
        signup = self.make(email="tendai@gmail.com")
        self.run_action("send_invitation", [signup])

        signup.refresh_from_db()
        self.assertEqual(len(mail.outbox), 1)
        self.assertIsNotNone(signup.invited_at)
        self.assertEqual(signup.status, TesterSignup.Status.INVITED)

    def test_a_second_send_does_not_email_them_twice(self):
        signup = self.make(email="tendai@gmail.com")
        self.run_action("send_invitation", [signup])
        response = self.run_action("send_invitation", [signup])

        self.assertEqual(len(mail.outbox), 1, "the same tester was emailed twice")
        self.assertTrue(any("already invited" in m for m in self.messages_from(response)))

    def test_resend_is_the_way_to_send_again(self):
        signup = self.make(email="tendai@gmail.com")
        self.run_action("send_invitation", [signup])
        self.run_action("resend_invitation", [signup])
        self.assertEqual(len(mail.outbox), 2)

    def test_non_google_addresses_are_skipped_and_said_so(self):
        yahoo = self.make(email="rudo@yahoo.com")
        response = self.run_action("send_invitation", [yahoo])

        yahoo.refresh_from_db()
        self.assertEqual(len(mail.outbox), 0)
        self.assertIsNone(yahoo.invited_at)
        self.assertTrue(any("Google account" in m for m in self.messages_from(response)))

    def test_a_mixed_selection_sends_to_the_ones_it_can(self):
        good = self.make(email="tendai@gmail.com")
        bad = self.make(email="rudo@yahoo.com")
        self.run_action("send_invitation", [good, bad])

        self.assertEqual([m.to[0] for m in mail.outbox], ["tendai@gmail.com"])
        good.refresh_from_db(); bad.refresh_from_db()
        self.assertIsNotNone(good.invited_at)
        self.assertIsNone(bad.invited_at)

    def test_a_failed_send_is_not_recorded_as_invited(self):
        """The dangerous case: marking someone invited who never got the email."""
        signup = self.make(email="tendai@gmail.com")

        with patch.object(EmailMultiAlternatives, "send", side_effect=SMTPException("refused")):
            with self.assertLogs("hymnal.emails", level="ERROR"):
                response = self.run_action("send_invitation", [signup])

        signup.refresh_from_db()
        self.assertIsNone(signup.invited_at)
        self.assertNotEqual(signup.status, TesterSignup.Status.INVITED)
        self.assertTrue(any("Could not send" in m for m in self.messages_from(response)))

    def test_preview_renders_without_sending(self):
        signup = self.make(email="tendai@gmail.com")
        response = self.run_action("preview_invitation", [signup])

        self.assertEqual(len(mail.outbox), 0)
        signup.refresh_from_db()
        self.assertIsNone(signup.invited_at)
        self.assertIn("Dear A,", response.content.decode())

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.console.EmailBackend")
    def test_it_says_so_when_email_is_not_actually_configured(self):
        """
        With EMAIL_ENABLED off, messages go to the log. Without this warning the
        run looks identical to one that really delivered.
        """
        signup = self.make(email="tendai@gmail.com")
        # The console backend prints the whole message; keep it out of the run.
        with redirect_stdout(io.StringIO()):
            response = self.run_action("send_invitation", [signup])
        self.assertTrue(
            any("not configured" in m for m in self.messages_from(response)),
            "sending with the console backend did not warn that nothing was delivered",
        )


class EmailTemplateRenderTests(ApiTestCase):
    """
    Guards against template syntax reaching a reader.

    Django's `{# #}` comment does not span lines — a multi-line one is not a
    comment at all and renders as visible text. That shipped into the top of
    the invitation once; this is what stops it shipping twice.
    """

    def setUp(self):
        super().setUp()
        self.signup = TesterSignup.objects.create(
            full_name="Tendai Moyo", email="tendai.moyo@gmail.com"
        )

    def test_no_template_syntax_survives_into_either_half(self):
        from hymnal.emails import render_invitation

        for name, body in zip(("text", "html"), render_invitation(self.signup)):
            with self.subTest(half=name):
                leftovers = re.findall(r"\{[#%{][^\n]{0,60}", body)
                self.assertEqual(leftovers, [], f"unrendered template syntax in the {name} half")

    def test_every_placeholder_was_filled(self):
        from hymnal.emails import render_invitation

        text, html = render_invitation(self.signup)
        for body in (text, html):
            self.assertIn("Tendai", body)
            self.assertIn(settings.PLAY_TESTING_URL, body)
            self.assertIn(settings.SITE_URL, body)

    def test_the_call_to_action_is_not_underlined(self):
        """`a { text-decoration:none }` lived in the <style> block this format
        drops, so it has to be on the element itself."""
        from hymnal.emails import render_invitation

        _, html = render_invitation(self.signup)
        cta = html[html.index("<a href="):]
        self.assertIn("text-decoration:none", cta[: cta.index(">")])


class DeliverabilityTests(ApiTestCase):
    """
    The message-level signals that decide spam placement.

    Authentication (SPF/DKIM/DMARC) does the heavy lifting and lives in DNS,
    but these are the parts the application controls.
    """

    def setUp(self):
        super().setUp()
        self.signup = TesterSignup.objects.create(
            full_name="Tendai Moyo", email="tendai@gmail.com"
        )

    @override_settings(
        EMAIL_SENDERS={"invitation": "AOG Hymns App <support@aogzim.org.zw>"},
        EMAIL_REPLY_TO={"invitation": "support@aogzim.org.zw"},
    )
    def test_the_message_id_is_on_the_sending_domain(self):
        """
        Django builds this from the server's hostname, which on shared hosting
        has nothing to do with the From address — a mismatch filters notice.
        """
        from hymnal.emails import build_invitation

        raw = build_invitation(self.signup).message()
        self.assertTrue(
            raw["Message-ID"].endswith("@aogzim.org.zw>"),
            f"Message-ID is not on the sending domain: {raw['Message-ID']}",
        )

    @override_settings(
        EMAIL_SENDERS={"invitation": "support@aogzim.org.zw"},
        EMAIL_REPLY_TO={"invitation": "support@aogzim.org.zw"},
    )
    def test_there_is_a_way_to_unsubscribe(self):
        from hymnal.emails import build_invitation

        raw = build_invitation(self.signup).message()
        self.assertIn("support@aogzim.org.zw", raw["List-Unsubscribe"])
        # One-click needs an HTTPS endpoint; claiming it with a mailto is worse
        # than not claiming it.
        self.assertIsNone(raw["List-Unsubscribe-Post"])

    def test_both_halves_say_why_it_arrived_and_how_to_stop_it(self):
        from hymnal.emails import render_invitation

        for half in render_invitation(self.signup):
            self.assertIn("signed up as a tester", half)
            self.assertIn("unsubscribe", half.lower())

    def test_it_is_never_html_only(self):
        """An HTML-only message is a spam signal in itself."""
        from hymnal.emails import build_invitation

        message = build_invitation(self.signup)
        self.assertTrue(message.body.strip(), "no plain-text part")
        self.assertEqual([kind for _, kind in message.alternatives], ["text/html"])


class WhatsAppInvitationTests(AdminTestCase):
    """The WhatsApp half of the invitation, and how the admin reports it."""

    def setUp(self):
        super().setUp()
        self.url = reverse("admin:hymnal_testersignup_changelist")
        self.signup = TesterSignup.objects.create(
            full_name="Tendai Moyo", email="tendai@gmail.com", phone="0771234567"
        )

    def run_action(self, action, signups):
        return self.client.post(
            self.url,
            {"action": action, "_selected_action": [str(s.pk) for s in signups]},
            follow=True,
        )

    def messages_from(self, response):
        return [m.message for m in response.context["messages"]]

    def test_the_message_is_plain_text_with_the_link(self):
        from hymnal.emails import render_whatsapp_invitation

        body = render_whatsapp_invitation(self.signup)
        self.assertIn(settings.PLAY_TESTING_URL, body)
        self.assertIn("Hello!", body)
        # Plain: no markdown, no HTML, no leftover template syntax.
        for token in ["<", "*_", "{{", "{%", "{#"]:
            self.assertNotIn(token, body)

    @patch("messaging.whatsapp.send_whatsapp", return_value="SM123")
    def test_sending_records_when_and_leaves_the_email_alone(self, send):
        self.run_action("send_invitation_whatsapp", [self.signup])

        self.signup.refresh_from_db()
        send.assert_called_once()
        self.assertEqual(send.call_args.args[0], "+263771234567")
        self.assertIsNotNone(self.signup.whatsapp_invited_at)
        # The two channels are tracked apart; this one sent no email.
        self.assertIsNone(self.signup.invited_at)
        self.assertEqual(len(mail.outbox), 0)

    @patch("messaging.whatsapp.send_whatsapp", return_value="SM123")
    def test_a_second_send_does_not_message_them_twice(self, send):
        self.run_action("send_invitation_whatsapp", [self.signup])
        response = self.run_action("send_invitation_whatsapp", [self.signup])
        self.assertEqual(send.call_count, 1)
        self.assertTrue(any("already messaged" in m for m in self.messages_from(response)))

    @patch("messaging.whatsapp.send_whatsapp", return_value="SM123")
    def test_someone_with_no_number_is_skipped_and_said_so(self, send):
        no_phone = TesterSignup.objects.create(full_name="No Phone", email="np@gmail.com")
        response = self.run_action("send_invitation_whatsapp", [no_phone])

        send.assert_not_called()
        no_phone.refresh_from_db()
        self.assertIsNone(no_phone.whatsapp_invited_at)
        self.assertTrue(any("no phone number" in m for m in self.messages_from(response)))

    @patch("messaging.whatsapp.send_whatsapp", return_value="SM123")
    def test_both_channels_in_one_action(self, send):
        self.run_action("send_invitation_both", [self.signup])

        self.signup.refresh_from_db()
        self.assertEqual(len(mail.outbox), 1)
        send.assert_called_once()
        self.assertIsNotNone(self.signup.invited_at)
        self.assertIsNotNone(self.signup.whatsapp_invited_at)

    def test_a_failed_whatsapp_is_not_recorded_as_sent(self):
        """The dangerous case, matching the email side."""
        from twilio.base.exceptions import TwilioRestException

        error = TwilioRestException(status=400, uri="/Messages", msg="outside window", code=63016)
        with patch("messaging.whatsapp.send_whatsapp", side_effect=error):
            with self.assertLogs("hymnal.emails", level="ERROR"):
                response = self.run_action("send_invitation_whatsapp", [self.signup])

        self.signup.refresh_from_db()
        self.assertIsNone(self.signup.whatsapp_invited_at)
        # The 24-hour rule is explained, not left as a bare error code.
        self.assertTrue(any("63016" in m for m in self.messages_from(response)))

    @override_settings(TWILIO_ACCOUNT_SID="", TWILIO_AUTH_TOKEN="", TWILIO_WHATSAPP_FROM="")
    def test_unconfigured_twilio_says_so_once(self):
        response = self.run_action("send_invitation_whatsapp", [self.signup])
        self.signup.refresh_from_db()
        self.assertIsNone(self.signup.whatsapp_invited_at)
        self.assertTrue(any("not configured" in m for m in self.messages_from(response)))

    @patch("messaging.whatsapp.send_whatsapp", return_value="SM1")
    def test_the_preview_shows_both_messages_and_sends_neither(self, send):
        response = self.run_action("preview_invitation", [self.signup])
        page = response.content.decode()
        self.assertIn("WhatsApp message", page)
        self.assertIn("Dear Tendai,", page)
        send.assert_not_called()
        self.assertEqual(len(mail.outbox), 0)


class WhatsAppTemplateVariableTests(ApiTestCase):
    """
    When a content template is configured, the two facts still have to reach
    the recipient — the template replaces the wording, not the information.
    """

    def setUp(self):
        super().setUp()
        self.signup = TesterSignup.objects.create(
            full_name="Tendai Moyo", email="t@gmail.com", phone="0771234567"
        )

    def test_the_variables_carry_the_name_and_the_link(self):
        import json

        from hymnal.emails import whatsapp_variables

        variables = json.loads(whatsapp_variables(self.signup))
        self.assertEqual(variables["1"], "Tendai")
        self.assertEqual(variables["2"], settings.PLAY_TESTING_URL)

    @override_settings(
        TWILIO_ACCOUNT_SID="AC1",
        TWILIO_AUTH_TOKEN="tok",
        TWILIO_WHATSAPP_FROM="whatsapp:+263771234567",
        TWILIO_CONTENT_SID="HXtemplate",
    )
    def test_a_configured_template_is_sent_with_those_variables(self):
        from unittest.mock import MagicMock

        from hymnal.emails import send_whatsapp_invitations

        client = MagicMock()
        client.messages.create.return_value = MagicMock(sid="SM_t1", status="queued")
        with patch("twilio.rest.Client", return_value=client):
            sent, failures = send_whatsapp_invitations([self.signup])

        self.assertEqual((len(sent), len(failures)), (1, 0))
        payload = client.messages.create.call_args.kwargs
        self.assertEqual(payload["content_sid"], "HXtemplate")
        self.assertIn("Tendai", payload["content_variables"])
        self.assertIn(settings.PLAY_TESTING_URL, payload["content_variables"])
        # The template replaces the body; sending both would be ambiguous.
        self.assertNotIn("body", payload)


class ContentVariableMappingTests(ApiTestCase):
    """
    Which placeholders a template has depends on how it was written, so the
    mapping is configuration. Sending one the template lacks is Twilio 63015.
    """

    def setUp(self):
        super().setUp()
        self.signup = TesterSignup.objects.create(
            full_name="Tendai Moyo", email="t@gmail.com", phone="0771234567"
        )

    def variables(self, mapping):
        import json

        from hymnal.emails import whatsapp_variables

        with override_settings(TWILIO_CONTENT_VARIABLES=mapping):
            raw = whatsapp_variables(self.signup)
        return json.loads(raw) if raw else None

    def test_a_text_template_gets_the_name_and_the_link(self):
        values = self.variables('{"1": "name", "2": "play_url"}')
        self.assertEqual(values, {"1": "Tendai", "2": settings.PLAY_TESTING_URL})

    def test_a_card_template_gets_only_the_name(self):
        """Its button carries the link, so a second variable would be rejected."""
        self.assertEqual(self.variables('{"1": "name"}'), {"1": "Tendai"})

    def test_a_template_with_no_variables_sends_none(self):
        self.assertIsNone(self.variables("{}"))

    def test_an_unknown_field_is_logged_and_left_out(self):
        with self.assertLogs("hymnal.emails", level="ERROR"):
            values = self.variables('{"1": "name", "2": "favourite_colour"}')
        self.assertEqual(values, {"1": "Tendai"})

    def test_broken_json_does_not_take_the_send_down(self):
        with self.assertLogs("hymnal.emails", level="ERROR"):
            self.assertIsNone(self.variables("not json at all"))
