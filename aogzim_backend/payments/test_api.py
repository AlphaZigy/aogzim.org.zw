"""
Payments.

Section 9.5 lists the situations this subsystem must survive, and each has a
test here: the payment succeeds but the browser closes, the callback arrives
twice, it arrives late, it arrives out of order, the payment fails, the payment
is reversed.

Paynow itself is stubbed. What cannot be verified without live credentials is
Paynow's own behaviour — that is what `manage.py paynowtest` is for. What
*can* be verified, and is, is everything this system does with the answers:
the hash check, the idempotency, and the state machine.
"""

from unittest.mock import patch

from django.test import override_settings
from django.urls import reverse

from accounts.models import AccessToken
from audit.models import AuditLog
from common.factories import make_attendee, make_contact, make_registration, priced_event
from common.testing import ApiTestCase
from events.test_api import user_with
from payments import paynow
from payments.models import Payment, PaymentTransaction
from payments.services import apply_gateway_status, build_payment
from registrations.models import Registration

KEY = "test-integration-key"


def signed(fields, key=KEY):
    """A message with a hash Paynow would have produced."""
    body = dict(fields)
    body["hash"] = paynow.sign(body, key)
    return body


class PaymentCase(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.event, self.categories = priced_event(code="NYC26", name="NYC 2026")
        self.contact = make_contact("Jane Doe", "0771234567")
        self.registrations = [
            make_registration(
                self.event, self.categories["Adult"], make_attendee(self.contact, "Jane Doe")
            ),
            make_registration(
                self.event, self.categories["Child"], make_attendee(self.contact, "John Doe")
            ),
        ]

    def payment(self, method=Payment.Method.ONLINE):
        return build_payment(
            event=self.event,
            contact=self.contact,
            registrations=self.registrations,
            method=method,
        )


# ------------------------------------------------------------------- hash --


class HashTests(ApiTestCase):
    """
    The hash is the whole protocol: it is what makes a callback trustworthy.
    """

    def test_a_message_verifies_against_its_own_hash(self):
        message = signed({"reference": "PAY-ABC123", "amount": "40.00", "status": "Paid"})
        self.assertTrue(paynow.verify(message, KEY))

    def test_a_tampered_amount_does_not_verify(self):
        message = signed({"reference": "PAY-ABC123", "amount": "40.00", "status": "Paid"})
        message["amount"] = "0.01"
        self.assertFalse(paynow.verify(message, KEY))

    def test_a_message_signed_with_another_key_does_not_verify(self):
        message = signed({"reference": "PAY-ABC123", "status": "Paid"}, key="someone-elses-key")
        self.assertFalse(paynow.verify(message, KEY))

    def test_a_message_with_no_hash_does_not_verify(self):
        self.assertFalse(paynow.verify({"reference": "PAY-ABC123"}, KEY))

    def test_the_hash_field_is_not_part_of_what_is_hashed(self):
        fields = {"reference": "PAY-ABC123", "status": "Paid"}
        self.assertEqual(paynow.sign(fields, KEY), paynow.sign(signed(fields), KEY))

    def test_order_changes_the_hash(self):
        """
        Which is why every message here is built in the documented order.
        """
        first = paynow.sign({"a": "1", "b": "2"}, KEY)
        second = paynow.sign({"b": "2", "a": "1"}, KEY)
        self.assertNotEqual(first, second)

    def test_paynow_statuses_map_to_outcomes(self):
        for status, expected in [
            ("Paid", "paid"),
            ("Awaiting Delivery", "paid"),
            ("Delivered", "paid"),
            ("Cancelled", "failed"),
            ("Failed", "failed"),
            ("Refunded", "refunded"),
            ("Created", "pending"),
            ("Sent", "pending"),
        ]:
            self.assertEqual(paynow.outcome(status), expected, status)

    def test_an_unknown_status_is_pending_not_failed(self):
        """
        Paynow adding a state must leave a payment waiting for the next poll,
        not cancel a member's place at a convention.
        """
        self.assertEqual(paynow.outcome("Something New"), "pending")
        self.assertEqual(paynow.outcome(""), "pending")


# ----------------------------------------------------------------- webhook --


@override_settings(PAYNOW_INTEGRATION_ID="1234", PAYNOW_INTEGRATION_KEY=KEY)
class WebhookTests(PaymentCase):
    def setUp(self):
        super().setUp()
        self.payment_row = self.payment()
        self.url = reverse("payments:paynow-webhook")

    def callback(self, status="Paid", reference=None, paynow_reference="PN-9001", amount=None):
        return signed(
            {
                "reference": reference or self.payment_row.reference,
                "paynowreference": paynow_reference,
                "amount": amount or f"{self.payment_row.amount:.2f}",
                "status": status,
                "pollurl": "https://www.paynow.co.zw/interface/pollTransaction?guid=x",
            }
        )

    def post(self, body):
        return self.client.post(self.url, body, format="json")

    def test_a_verified_paid_callback_settles_the_payment(self):
        response = self.post(self.callback())
        self.assertEqual(response.status_code, 200)

        self.payment_row.refresh_from_db()
        self.assertEqual(self.payment_row.status, Payment.Status.PAID)

    def test_it_confirms_every_registration_the_payment_covers(self):
        self.post(self.callback())
        for registration in self.registrations:
            registration.refresh_from_db()
            self.assertEqual(registration.status, Registration.Status.CONFIRMED)
            self.assertEqual(registration.payment_status, Registration.PaymentStatus.PAID)

    def test_an_unverified_callback_changes_nothing(self):
        """
        The frontend never says a payment succeeded, and neither does anyone
        who can reach the webhook URL without the integration key.
        """
        forged = self.callback()
        forged["hash"] = "A" * 128

        response = self.post(forged)
        self.assertEqual(response.status_code, 200, "a gateway that gets an error retries")

        self.payment_row.refresh_from_db()
        self.assertEqual(self.payment_row.status, Payment.Status.PENDING)

    def test_an_unverified_callback_is_still_recorded(self):
        forged = self.callback()
        forged["hash"] = "A" * 128
        self.post(forged)

        record = PaymentTransaction.objects.get()
        self.assertFalse(record.signature_valid)
        self.assertIn("did not verify", record.note)

    def test_a_callback_delivered_twice_pays_once(self):
        body = self.callback()
        self.post(body)
        first = Payment.objects.get(pk=self.payment_row.pk).paid_at

        self.post(body)
        self.payment_row.refresh_from_db()

        self.assertEqual(self.payment_row.paid_at, first)
        self.assertEqual(
            PaymentTransaction.objects.filter(status_reported="Paid").count(),
            1,
            "the duplicate was stored as a second transaction",
        )

    def test_progress_callbacks_are_each_recorded(self):
        """
        Paynow reports a transaction several times as it moves. Keying
        idempotency on the reference alone would make the Paid that matters
        look like a duplicate of the Created that preceded it.
        """
        for status in ["Created", "Sent", "Paid"]:
            self.post(self.callback(status=status))

        self.assertEqual(PaymentTransaction.objects.count(), 3)
        self.payment_row.refresh_from_db()
        self.assertEqual(self.payment_row.status, Payment.Status.PAID)

    def test_a_stale_callback_after_payment_does_not_unsettle_it(self):
        """The callback arrives late, and out of order."""
        self.post(self.callback(status="Paid"))
        self.post(self.callback(status="Sent"))

        self.payment_row.refresh_from_db()
        self.assertEqual(self.payment_row.status, Payment.Status.PAID)

    def test_a_cancelled_callback_fails_the_payment_and_keeps_the_registrations(self):
        self.post(self.callback(status="Cancelled"))

        self.payment_row.refresh_from_db()
        self.assertEqual(self.payment_row.status, Payment.Status.FAILED)

        for registration in self.registrations:
            registration.refresh_from_db()
            self.assertEqual(registration.payment_status, Registration.PaymentStatus.FAILED)
            self.assertEqual(registration.status, Registration.Status.PENDING)
            self.assertTrue(Registration.objects.filter(pk=registration.pk).exists())

    def test_a_late_failure_after_payment_is_ignored(self):
        self.post(self.callback(status="Paid"))
        self.post(self.callback(status="Cancelled", paynow_reference="PN-9002"))

        self.payment_row.refresh_from_db()
        self.assertEqual(self.payment_row.status, Payment.Status.PAID)

    def test_a_callback_for_an_unknown_reference_is_stored_not_acted_on(self):
        self.post(self.callback(reference="PAY-NOTHING"))

        record = PaymentTransaction.objects.get()
        self.assertIsNone(record.payment)
        self.assertIn("No payment", record.note)

    def test_a_mismatched_amount_is_still_settled_but_logged(self):
        """
        The money has moved. Refusing to record it leaves the books further
        from the truth, not closer — so it settles, and shouts.
        """
        with self.assertLogs("payments.services", level="ERROR") as logs:
            self.post(self.callback(amount="1.00"))

        self.payment_row.refresh_from_db()
        self.assertEqual(self.payment_row.status, Payment.Status.PAID)
        self.assertIn("Reconcile", "".join(logs.output))

    def test_settling_is_audited(self):
        self.post(self.callback())
        entry = AuditLog.objects.filter(action="payments.verify").first()
        self.assertIn(self.payment_row.reference, entry.summary)


# ---------------------------------------------------------------- initiate --


@override_settings(PAYNOW_INTEGRATION_ID="1234", PAYNOW_INTEGRATION_KEY=KEY)
class InitiateTests(PaymentCase):
    def setUp(self):
        super().setUp()
        self.url = reverse("payments:initiate")

    def payload(self, **extra):
        body = {
            "references": [registration.reference for registration in self.registrations],
            "phone": "0771234567",
        }
        body.update(extra)
        return body

    def stub(self):
        return patch(
            "payments.paynow.initiate",
            return_value=(
                "https://www.paynow.co.zw/Payment/ConfirmPayment/12345",
                "https://www.paynow.co.zw/interface/pollTransaction?guid=abc",
                {"status": "Ok", "pollurl": "https://www.paynow.co.zw/interface/pollTransaction?guid=abc"},
            ),
        )

    def test_it_returns_somewhere_to_send_the_member(self):
        with self.stub():
            response = self.client.post(self.url, self.payload(), format="json")

        self.assertEqual(response.status_code, 201)
        self.assertIn("paynow.co.zw", response.data["redirect_url"])

    def test_the_amount_is_the_locked_prices_not_a_submitted_figure(self):
        with self.stub():
            response = self.client.post(
                self.url, self.payload(amount="0.01"), format="json"
            )
        self.assertEqual(response.data["payment"]["amount"], "30.00")

    def test_one_payment_covers_both_registrations(self):
        with self.stub():
            response = self.client.post(self.url, self.payload(), format="json")
        self.assertEqual(len(response.data["payment"]["items"]), 2)

    def test_a_wrong_phone_number_cannot_pay_for_someone_else(self):
        response = self.client.post(self.url, self.payload(phone="0779999999"), format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Payment.objects.count(), 0)

    def test_references_from_two_contacts_are_refused(self):
        other = make_contact("Someone Else", "0778888888")
        theirs = make_registration(
            self.event, self.categories["Adult"], make_attendee(other, "Someone Else")
        )

        response = self.client.post(
            self.url,
            self.payload(
                references=[self.registrations[0].reference, theirs.reference]
            ),
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("different people", response.data["detail"])

    def test_an_invented_reference_is_refused(self):
        response = self.client.post(
            self.url, self.payload(references=["NYC26-XXXXX"]), format="json"
        )
        self.assertEqual(response.status_code, 400)

    def test_a_free_event_has_nothing_to_pay(self):
        self.event.payment_required = False
        self.event.save(update_fields=["payment_required"])

        response = self.client.post(self.url, self.payload(), format="json")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["code"], "free")

    def test_an_already_paid_registration_is_not_charged_twice(self):
        for registration in self.registrations:
            registration.payment_status = Registration.PaymentStatus.PAID
            registration.save(update_fields=["payment_status"])

        response = self.client.post(self.url, self.payload(), format="json")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["code"], "settled")

    @override_settings(PAYNOW_INTEGRATION_ID="", PAYNOW_INTEGRATION_KEY="")
    def test_an_unconfigured_gateway_says_so_plainly(self):
        response = self.client.post(self.url, self.payload(), format="json")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.data["code"], "gateway_unavailable")
        self.assertEqual(Payment.objects.count(), 0)

    def test_a_gateway_error_does_not_leave_a_phantom_payment(self):
        with patch("payments.paynow.initiate", side_effect=paynow.PaynowError("declined")):
            response = self.client.post(self.url, self.payload(), format="json")

        self.assertEqual(response.status_code, 502)
        self.assertEqual(
            Payment.objects.count(), 0, "a payment was left behind for a transaction that never started"
        )


# ------------------------------------------------------------------ status --


@override_settings(PAYNOW_INTEGRATION_ID="1234", PAYNOW_INTEGRATION_KEY=KEY)
class StatusTests(PaymentCase):
    """The answer to "the payment succeeded but the browser closed"."""

    def setUp(self):
        super().setUp()
        self.payment_row = self.payment()
        PaymentTransaction.objects.create(
            payment=self.payment_row,
            provider="paynow",
            provider_reference=f"{self.payment_row.reference}:initiate",
            kind=PaymentTransaction.Kind.INITIATE,
            payload={"pollurl": "https://www.paynow.co.zw/interface/pollTransaction?guid=abc"},
        )
        self.url = reverse("payments:status")

    def test_a_pending_payment_is_polled_before_answering(self):
        answer = signed({"reference": self.payment_row.reference, "paynowreference": "PN-1", "amount": "30.00", "status": "Paid"})

        with patch("payments.paynow.poll", return_value=answer):
            response = self.client.post(
                self.url,
                {"reference": self.payment_row.reference, "phone": "0771234567"},
                format="json",
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "paid")

    def test_polling_confirms_the_registrations(self):
        answer = signed({"reference": self.payment_row.reference, "paynowreference": "PN-1", "amount": "30.00", "status": "Paid"})

        with patch("payments.paynow.poll", return_value=answer):
            self.client.post(
                self.url,
                {"reference": self.payment_row.reference, "phone": "0771234567"},
                format="json",
            )

        for registration in self.registrations:
            registration.refresh_from_db()
            self.assertEqual(registration.status, Registration.Status.CONFIRMED)

    def test_a_settled_payment_is_not_polled_again(self):
        self.payment_row.mark_paid()
        with patch("payments.paynow.poll") as polled:
            self.client.post(
                self.url,
                {"reference": self.payment_row.reference, "phone": "0771234567"},
                format="json",
            )
        polled.assert_not_called()

    def test_a_gateway_that_cannot_be_reached_does_not_break_the_page(self):
        with patch("payments.paynow.poll", side_effect=paynow.PaynowError("timeout")):
            response = self.client.post(
                self.url,
                {"reference": self.payment_row.reference, "phone": "0771234567"},
                format="json",
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "pending")

    def test_the_wrong_number_gets_the_same_answer_as_an_unknown_reference(self):
        wrong = self.client.post(
            self.url,
            {"reference": self.payment_row.reference, "phone": "0779999999"},
            format="json",
        )
        unknown = self.client.post(
            self.url, {"reference": "PAY-NOTHING", "phone": "0771234567"}, format="json"
        )
        self.assertEqual(wrong.status_code, 404)
        self.assertEqual(unknown.status_code, 404)


# ------------------------------------------------------------------- cash --


class CashTests(PaymentCase):
    """Section 9.3 — organiser-controlled, and the organiser is named."""

    def setUp(self):
        super().setUp()
        self.officer = user_with(
            ["events.view", "registrations.view", "payments.view", "payments.record_cash"],
            all_events=True,
        )
        _token, plain = AccessToken.objects.issue(self.officer)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {plain}")
        self.url = reverse("events:payment-list", kwargs={"event_id": self.event.pk})

    def payload(self, **extra):
        body = {
            "references": [registration.reference for registration in self.registrations],
            "note": "received at the desk",
        }
        body.update(extra)
        return body

    def test_recording_cash_settles_the_registrations(self):
        response = self.client.post(self.url, self.payload(), format="json")
        self.assertEqual(response.status_code, 201)

        for registration in self.registrations:
            registration.refresh_from_db()
            self.assertEqual(registration.status, Registration.Status.CONFIRMED)
            self.assertEqual(registration.payment_status, Registration.PaymentStatus.PAID)

    def test_the_organiser_who_took_it_is_recorded(self):
        self.client.post(self.url, self.payload(), format="json")
        payment = Payment.objects.get()
        self.assertEqual(payment.recorded_by, self.officer)
        self.assertEqual(payment.method, Payment.Method.CASH)

    def test_it_is_audited_with_the_amount_and_the_person(self):
        self.client.post(self.url, self.payload(), format="json")
        entry = AuditLog.objects.filter(action="payments.record_cash").first()

        self.assertIn("Test Organiser", entry.summary)
        self.assertIn("Jane Doe", entry.summary)
        self.assertIn("30.00", entry.summary)

    def test_a_member_cannot_record_their_own_cash(self):
        self.client.credentials()
        response = self.client.post(self.url, self.payload(), format="json")
        self.assertEqual(response.status_code, 401)

    def test_viewing_payments_does_not_imply_recording_cash(self):
        viewer = user_with(
            ["events.view", "payments.view"],
            all_events=True,
            email="viewer@aogzim.org.zw",
            slug="viewer",
        )
        _token, plain = AccessToken.objects.issue(viewer)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {plain}")

        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.assertEqual(self.client.post(self.url, self.payload(), format="json").status_code, 403)

    def test_registrations_from_two_people_cannot_share_one_receipt(self):
        other = make_contact("Someone Else", "0778888888")
        theirs = make_registration(
            self.event, self.categories["Adult"], make_attendee(other, "Someone Else")
        )

        response = self.client.post(
            self.url,
            self.payload(references=[self.registrations[0].reference, theirs.reference]),
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("different people", response.data["detail"])

    def test_the_list_reports_what_has_been_collected(self):
        self.client.post(self.url, self.payload(), format="json")
        response = self.client.get(self.url)

        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["collected"], "30.00")
        self.assertEqual(response.data["currency"], "USD")


# ----------------------------------------------------------------- refund --


class RefundTests(PaymentCase):
    def setUp(self):
        super().setUp()
        self.payment_row = self.payment()
        self.user = user_with(
            ["events.view", "payments.view", "payments.refund"], all_events=True
        )
        _token, plain = AccessToken.objects.issue(self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {plain}")
        self.url = reverse(
            "payments:refund", kwargs={"reference": self.payment_row.reference}
        )

    def test_a_paid_payment_can_be_reversed(self):
        self.payment_row.mark_paid()
        response = self.client.post(self.url, {"reason": "member withdrew"}, format="json")

        self.assertEqual(response.status_code, 200)
        self.registrations[0].refresh_from_db()
        self.assertEqual(
            self.registrations[0].payment_status, Registration.PaymentStatus.REFUNDED
        )

    def test_an_unpaid_payment_cannot_be_refunded(self):
        self.assertEqual(self.client.post(self.url, {}, format="json").status_code, 409)

    def test_the_reason_is_audited(self):
        self.payment_row.mark_paid()
        self.client.post(self.url, {"reason": "member withdrew"}, format="json")

        entry = AuditLog.objects.filter(action="payments.refund").first()
        self.assertIn("member withdrew", entry.summary)

    def test_view_does_not_imply_refund(self):
        self.payment_row.mark_paid()
        viewer = user_with(
            ["events.view", "payments.view"],
            all_events=True,
            email="viewer2@aogzim.org.zw",
            slug="viewer2",
        )
        _token, plain = AccessToken.objects.issue(viewer)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {plain}")

        self.assertEqual(self.client.post(self.url, {}, format="json").status_code, 403)


class ConcurrencyTests(PaymentCase):
    """
    The guarantee is the database constraint, not the check before it.

    Two callbacks arriving at once would both pass a "have we seen this?"
    query. Only the unique index stops the second one.
    """

    def test_the_second_identical_message_is_refused_by_the_constraint(self):
        payment = self.payment()
        message = {"reference": payment.reference, "status": "Paid", "amount": "30.00"}

        first = apply_gateway_status(
            payment,
            status="Paid",
            provider_reference="PN-1",
            payload=message,
            kind=PaymentTransaction.Kind.CALLBACK,
            signature_valid=True,
        )
        second = apply_gateway_status(
            payment,
            status="Paid",
            provider_reference="PN-1",
            payload=message,
            kind=PaymentTransaction.Kind.CALLBACK,
            signature_valid=True,
        )

        self.assertTrue(first)
        self.assertFalse(second)
        self.assertEqual(PaymentTransaction.objects.count(), 1)
