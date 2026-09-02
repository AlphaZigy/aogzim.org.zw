from unittest.mock import patch

from django.test import override_settings
from django.urls import reverse

from common.testing import ApiTestCase
from messaging.models import InboundMessage
from messaging.whatsapp import to_whatsapp


class NumberFormatTests(ApiTestCase):
    def test_it_adds_the_prefix_once(self):
        self.assertEqual(to_whatsapp("+263771234567"), "whatsapp:+263771234567")
        self.assertEqual(to_whatsapp("whatsapp:+263771234567"), "whatsapp:+263771234567")

    def test_an_empty_number_is_refused(self):
        with self.assertRaises(ValueError):
            to_whatsapp("")


@override_settings(TWILIO_VALIDATE_SIGNATURE=False)
class WebhookTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.url = reverse("messaging:whatsapp-inbound")

    def post(self, **fields):
        return self.client.post(self.url, {
            "From": "whatsapp:+263771234567",
            "To": "whatsapp:+14155238886",
            "Body": "Thank you, I have installed it",
            "MessageSid": "SM123",
            "ProfileName": "Tendai",
            **fields,
        })

    def test_it_replies_with_twiml(self):
        response = self.post()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/xml")
        body = response.content.decode()
        self.assertIn("<Response><Message>", body)
        self.assertIn("Thank you for your message. God bless you.", body)

    def test_the_message_is_recorded_not_only_answered(self):
        """An auto-reply on its own would swallow what they actually said."""
        self.post()
        message = InboundMessage.objects.get()
        self.assertEqual(message.from_number, "+263771234567")
        self.assertEqual(message.body, "Thank you, I have installed it")
        self.assertEqual(message.profile_name, "Tendai")
        self.assertFalse(message.handled)

    def test_a_reply_is_matched_to_the_tester_who_sent_it(self):
        from hymnal.models import TesterSignup

        TesterSignup.objects.create(
            full_name="Tendai Moyo", email="t@gmail.com", phone="0771234567"
        )
        self.post()
        self.assertEqual(InboundMessage.objects.get().tester.full_name, "Tendai Moyo")

    def test_xml_in_the_reply_cannot_break_the_document(self):
        response = self.post(Body="<Message>injected</Message> & more")
        self.assertEqual(response.content.decode().count("<Message>"), 1)

    def test_a_browser_visit_explains_the_endpoint(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertIn("Twilio", response.content.decode())


class WebhookSignatureTests(ApiTestCase):
    """The URL is public, so an unsigned call must be refused."""

    @override_settings(TWILIO_VALIDATE_SIGNATURE=True, TWILIO_AUTH_TOKEN="a-token")
    def test_an_unsigned_call_is_rejected(self):
        response = self.client.post(
            reverse("messaging:whatsapp-inbound"),
            {"From": "whatsapp:+263771234567", "Body": "hello"},
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(InboundMessage.objects.exists())

    @override_settings(TWILIO_VALIDATE_SIGNATURE=True, TWILIO_AUTH_TOKEN="")
    def test_validation_on_with_no_token_refuses_rather_than_waves_through(self):
        response = self.client.post(
            reverse("messaging:whatsapp-inbound"), {"From": "x", "Body": "hello"}
        )
        self.assertEqual(response.status_code, 403)

    @override_settings(
        TWILIO_VALIDATE_SIGNATURE=True,
        TWILIO_AUTH_TOKEN="a-token",
        TWILIO_WEBHOOK_URL="https://api.aogzim.org.zw/whatsapp/inbound/",
    )
    def test_a_correctly_signed_call_is_accepted(self):
        from twilio.request_validator import RequestValidator

        fields = {"From": "whatsapp:+263771234567", "Body": "hello", "MessageSid": "SM1"}
        signature = RequestValidator("a-token").compute_signature(
            "https://api.aogzim.org.zw/whatsapp/inbound/", fields
        )
        response = self.client.post(
            reverse("messaging:whatsapp-inbound"), fields, HTTP_X_TWILIO_SIGNATURE=signature
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(InboundMessage.objects.exists())


class ContentTemplateTests(ApiTestCase):
    """
    TWILIO_CONTENT_SID is optional and blank is the normal starting state.

    It only exists once Meta has approved a template, which you need to message
    someone who has not written to you in the last 24 hours. Empty means the
    message text is sent as-is, which is what the sandbox wants.
    """

    SETTINGS = dict(
        TWILIO_ACCOUNT_SID="AC1",
        TWILIO_AUTH_TOKEN="token",
        TWILIO_WHATSAPP_FROM="whatsapp:+14155238886",
    )

    def send_and_capture(self, **overrides):
        from unittest.mock import MagicMock

        from messaging.whatsapp import send_whatsapp

        client = MagicMock()
        # A real send returns an object with a string sid; the outbound log
        # stores it, so the stub has to look like one.
        client.messages.create.return_value = MagicMock(sid="SM_test_1", status="queued")
        with override_settings(**{**self.SETTINGS, **overrides}):
            with patch("twilio.rest.Client", return_value=client):
                send_whatsapp("+263771234567", "Hello! Here is your link")
        return client.messages.create.call_args.kwargs

    def test_blank_sends_the_message_text(self):
        payload = self.send_and_capture(TWILIO_CONTENT_SID="")
        self.assertEqual(payload["body"], "Hello! Here is your link")
        self.assertNotIn("content_sid", payload)

    def test_set_sends_the_approved_template_instead(self):
        payload = self.send_and_capture(TWILIO_CONTENT_SID="HX123")
        self.assertEqual(payload["content_sid"], "HX123")
        self.assertNotIn("body", payload)

    def test_the_number_always_carries_the_whatsapp_prefix(self):
        payload = self.send_and_capture(TWILIO_CONTENT_SID="")
        self.assertEqual(payload["to"], "whatsapp:+263771234567")


class OutboundLogTests(ApiTestCase):
    """
    Every send is recorded, and the record is what a delivery failure updates.

    Without this, `messages.create` returning `queued` is the last thing anyone
    ever learns about a message.
    """

    SETTINGS = dict(
        TWILIO_ACCOUNT_SID="AC1",
        TWILIO_AUTH_TOKEN="token",
        TWILIO_WHATSAPP_FROM="whatsapp:+14155238886",
        TWILIO_CONTENT_SID="",
    )

    def send(self, sid="SM_log_1"):
        from unittest.mock import MagicMock

        from messaging.whatsapp import send_whatsapp

        client = MagicMock()
        client.messages.create.return_value = MagicMock(sid=sid, status="queued")
        with override_settings(**self.SETTINGS):
            with patch("twilio.rest.Client", return_value=client):
                send_whatsapp("+263771234567", "hello", purpose="tester-invitation")
        return client

    def test_a_send_is_recorded_as_queued(self):
        from messaging.models import OutboundMessage

        self.send()
        record = OutboundMessage.objects.get()
        self.assertEqual(record.message_sid, "SM_log_1")
        self.assertEqual(record.to_number, "+263771234567")
        self.assertEqual(record.status, "queued")
        self.assertEqual(record.purpose, "tester-invitation")
        self.assertFalse(record.arrived)

    @override_settings(TWILIO_STATUS_CALLBACK_URL="https://api.aogzim.org.zw/whatsapp/status/")
    def test_twilio_is_asked_to_report_the_outcome(self):
        client = self.send()
        self.assertEqual(
            client.messages.create.call_args.kwargs["status_callback"],
            "https://api.aogzim.org.zw/whatsapp/status/",
        )

    @override_settings(TWILIO_VALIDATE_SIGNATURE=False)
    def test_a_failure_callback_records_why(self):
        from messaging.models import OutboundMessage

        self.send()
        self.client.post(reverse("messaging:whatsapp-status"), {
            "MessageSid": "SM_log_1",
            "MessageStatus": "failed",
            "ErrorCode": "63016",
            "ErrorMessage": "Message failed to send outside the 24 hour window",
            "To": "whatsapp:+263771234567",
        })
        record = OutboundMessage.objects.get()
        self.assertEqual(record.status, "failed")
        self.assertEqual(record.error_code, "63016")
        self.assertTrue(record.gave_up)

    @override_settings(TWILIO_VALIDATE_SIGNATURE=False)
    def test_a_delivery_callback_records_success(self):
        from messaging.models import OutboundMessage

        self.send()
        self.client.post(reverse("messaging:whatsapp-status"),
                         {"MessageSid": "SM_log_1", "MessageStatus": "delivered"})
        self.assertTrue(OutboundMessage.objects.get().arrived)

    @override_settings(TWILIO_VALIDATE_SIGNATURE=True, TWILIO_AUTH_TOKEN="a-token")
    def test_an_unsigned_status_callback_is_rejected(self):
        """It is a public URL, so anyone could otherwise rewrite our records."""
        from messaging.models import OutboundMessage

        self.send()
        response = self.client.post(reverse("messaging:whatsapp-status"),
                                    {"MessageSid": "SM_log_1", "MessageStatus": "delivered"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(OutboundMessage.objects.get().status, "queued")


class VariableMismatchTests(ApiTestCase):
    """
    Catching Twilio 63015 before it happens.

    A template's placeholders and the ones this project sends have to agree.
    They only disagree at send time, after the admin has said "queued".
    """

    def test_agreement_is_silent(self):
        from messaging.whatsapp import variable_mismatch

        self.assertIsNone(variable_mismatch(["1", "2"], ["1", "2"]))
        self.assertIsNone(variable_mismatch([], []))

    def test_a_card_template_with_the_text_mapping_is_caught(self):
        """The exact trap: card template, link in the button, {{2}} still sent."""
        from messaging.whatsapp import variable_mismatch

        problem = variable_mismatch(["1"], ["1", "2"])
        self.assertIn("{{2}}", problem)
        self.assertIn("does not have", problem)

    def test_a_template_expecting_more_than_we_send_is_caught(self):
        from messaging.whatsapp import variable_mismatch

        problem = variable_mismatch(["1", "2"], ["1"])
        self.assertIn("{{2}}", problem)
        self.assertIn("expects", problem)

    def test_positions_given_as_numbers_still_compare(self):
        from messaging.whatsapp import variable_mismatch

        self.assertIsNone(variable_mismatch([1, 2], ["1", "2"]))
