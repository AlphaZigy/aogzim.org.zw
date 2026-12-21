"""
Payments.

Section 9.5 lists the situations this has to survive, and each one has a test
here: the browser closes after the gateway succeeded, the callback arrives
twice, it arrives late, the payment fails, the payment is reversed.

The important structural claim is that a duplicate callback cannot become a
second payment. That is enforced by a unique constraint on
`PaymentTransaction.provider_reference` rather than by a check in a handler,
because two simultaneous deliveries would both pass the check.
"""

from django.db import IntegrityError, transaction

from common.factories import make_attendee, make_contact, make_registration, priced_event
from common.testing import ApiTestCase
from payments.models import Payment, PaymentItem, PaymentTransaction
from registrations.models import Registration


class PaymentTestCase(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.event, self.categories = priced_event()
        self.contact = make_contact("Jane Doe", "0771234567")

    def register(self, name, category="Adult"):
        return make_registration(
            self.event, self.categories[category], make_attendee(self.contact, name)
        )

    def make_payment(self, registrations, method=Payment.Method.ONLINE):
        total = sum(r.amount for r in registrations)
        payment = Payment.objects.create(
            event=self.event, contact=self.contact, amount=total, method=method
        )
        for registration in registrations:
            PaymentItem.objects.create(
                payment=payment, registration=registration, amount=registration.amount
            )
        return payment


class OnePaymentManyRegistrationsTests(PaymentTestCase):
    """Section 9.4 — the family case."""

    def test_one_payment_covers_three_registrations(self):
        people = [self.register("Jane Doe", "Adult"), self.register("John Doe", "Child"),
                  self.register("Mary Doe", "Child")]
        payment = self.make_payment(people)

        self.assertEqual(int(payment.amount), 40)
        self.assertEqual(payment.items.count(), 3)
        self.assertEqual(payment.registrations.count(), 3)

    def test_each_line_keeps_its_own_amount(self):
        """So a $40 family payment still reconciles to $20 + $10 + $10."""
        payment = self.make_payment(
            [self.register("Jane Doe", "Adult"), self.register("John Doe", "Child")]
        )
        amounts = sorted(int(item.amount) for item in payment.items.all())
        self.assertEqual(amounts, [10, 20])

    def test_paying_confirms_every_registration_it_covers(self):
        people = [self.register("Jane Doe"), self.register("John Doe", "Child")]
        payment = self.make_payment(people)
        payment.mark_paid()

        for registration in people:
            registration.refresh_from_db()
            self.assertEqual(registration.status, Registration.Status.CONFIRMED)
            self.assertEqual(registration.payment_status, Registration.PaymentStatus.PAID)

    def test_a_registration_cannot_be_deleted_out_from_under_a_payment(self):
        registration = self.register("Jane Doe")
        self.make_payment([registration])
        with self.assertRaises(Exception):
            registration.delete()


class IdempotencyTests(PaymentTestCase):
    """A callback delivered twice must not pay twice."""

    def setUp(self):
        super().setUp()
        self.registration = self.register("Jane Doe")
        self.payment = self.make_payment([self.registration])

    def record(self, reference="PN-12345", status="Paid"):
        return PaymentTransaction.objects.create(
            payment=self.payment,
            provider_reference=reference,
            status_reported=status,
            amount_reported=self.payment.amount,
            signature_valid=True,
        )

    def test_the_same_gateway_reference_cannot_be_stored_twice(self):
        self.record()
        with transaction.atomic(), self.assertRaises(IntegrityError):
            self.record()

    def test_marking_paid_twice_is_harmless(self):
        self.assertTrue(self.payment.mark_paid())
        first_paid_at = self.payment.paid_at

        self.assertFalse(self.payment.mark_paid(), "a second callback re-settled the payment")
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.paid_at, first_paid_at)

    def test_a_duplicate_callback_does_not_confirm_twice(self):
        self.payment.mark_paid()
        self.registration.refresh_from_db()
        confirmed_at = self.registration.confirmed_at

        self.payment.mark_paid()
        self.registration.refresh_from_db()
        self.assertEqual(self.registration.confirmed_at, confirmed_at)

    def test_a_late_callback_after_cash_was_recorded_changes_nothing(self):
        """
        The organiser took cash; the online attempt then settled late. The
        registration must not be paid twice over, and the payment must not
        flip status.
        """
        self.payment.mark_paid(note="cash at the desk")
        self.payment.mark_paid(note="late gateway callback")

        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, Payment.Status.PAID)
        self.assertEqual(self.payment.received_note, "cash at the desk")

    def test_the_raw_payload_is_kept(self):
        """A dispute is argued from what the gateway said, not our summary."""
        payload = {"reference": "PN-12345", "status": "Paid", "amount": "20.00"}
        record = PaymentTransaction.objects.create(
            payment=self.payment, provider_reference="PN-12345", payload=payload
        )
        record.refresh_from_db()
        self.assertEqual(record.payload, payload)


class FailureTests(PaymentTestCase):
    def setUp(self):
        super().setUp()
        self.registration = self.register("Jane Doe")
        self.payment = self.make_payment([self.registration])

    def test_a_failed_payment_keeps_the_registration(self):
        """
        The member usually tries again. Deleting their details would make
        them start over, which is how a failed card becomes a lost delegate.
        """
        self.payment.mark_failed("insufficient funds")
        self.registration.refresh_from_db()

        self.assertEqual(self.registration.payment_status, Registration.PaymentStatus.FAILED)
        self.assertEqual(self.registration.status, Registration.Status.PENDING)
        self.assertTrue(Registration.objects.filter(pk=self.registration.pk).exists())

    def test_a_registration_is_never_confirmed_before_its_payment(self):
        """Section 14.2 — error prevention."""
        self.assertEqual(self.registration.status, Registration.Status.PENDING)
        self.payment.mark_failed()
        self.registration.refresh_from_db()
        self.assertNotEqual(self.registration.status, Registration.Status.CONFIRMED)

    def test_a_paid_payment_cannot_be_marked_failed_by_a_late_callback(self):
        self.payment.mark_paid()
        self.assertFalse(self.payment.mark_failed("late failure notice"))
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, Payment.Status.PAID)

    def test_a_refund_reverses_every_registration(self):
        self.payment.mark_paid()
        self.assertTrue(self.payment.refund("member withdrew"))

        self.registration.refresh_from_db()
        self.assertEqual(self.registration.payment_status, Registration.PaymentStatus.REFUNDED)

    def test_only_a_paid_payment_can_be_refunded(self):
        self.assertFalse(self.payment.refund())


class CashTests(PaymentTestCase):
    """Section 9.3 — cash is organiser-controlled, and the organiser is named."""

    def test_the_organiser_who_took_the_money_is_recorded(self):
        from accounts.models import User

        officer = User.objects.create_user(
            email="officer@aogzim.org.zw", password="pw", full_name="Rudo Chikafu"
        )
        registration = self.register("Jane Doe")
        payment = self.make_payment([registration], method=Payment.Method.CASH)
        payment.recorded_by = officer
        payment.save(update_fields=["recorded_by"])
        payment.mark_paid(note="received at the desk")

        payment.refresh_from_db()
        self.assertEqual(payment.recorded_by, officer)
        self.assertEqual(payment.method, Payment.Method.CASH)


class ReferenceTests(PaymentTestCase):
    def test_payment_references_are_prefixed_and_unique(self):
        references = set()
        for index in range(20):
            registration = self.register(f"Person {index}")
            payment = self.make_payment([registration])
            self.assertTrue(payment.reference.startswith("PAY-"))
            references.add(payment.reference)
        self.assertEqual(len(references), 20)
