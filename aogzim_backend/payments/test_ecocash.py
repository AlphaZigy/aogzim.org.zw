"""
EcoCash, receipts, the treasurer's check, and the documents that leave.

The rules being proved, because this is public money:

* an EcoCash payment counts only after a treasurer — not whoever captured it —
  finds it on the statement;
* one EcoCash transaction pays once, whoever types it in;
* the number a payment went to is kept, however often the number changes;
* every settled payment has a receipt number, counted per event;
* cash an organiser holds is visible until the treasurer receives it;
* nothing is downloaded without an audit entry, and the document carries it.
"""

from datetime import timedelta
from io import BytesIO, StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from accounts.access import forget
from accounts.models import AccessToken, Role, User, UserRole
from audit.models import AuditLog
from common.factories import make_attendee, make_contact, make_registration, priced_event
from common.testing import ApiTestCase
from events.models import EventUserAssignment
from org.models import Region
from payments.models import Payment, ReceivingNumber
from registrations.models import Registration


class MoneyCase(ApiTestCase):
    def setUp(self):
        super().setUp()
        call_command("seed_rbac", stdout=StringIO())
        self.event, self.categories = priced_event(code="NYC26", name="NYC 2026")
        self.masvingo = Region.objects.create(name="Masvingo")
        self.gokwe = Region.objects.create(name="Gokwe")
        self.contact = make_contact("Jane Doe", "0771234567")
        self.family = [
            make_registration(self.event, self.categories["Adult"],
                              make_attendee(self.contact, "Jane Doe"), region=self.masvingo),
            make_registration(self.event, self.categories["Child"],
                              make_attendee(self.contact, "John Doe"), region=self.masvingo),
        ]
        self.organiser = self.person("organiser@example.com", event_role="event-administrator")
        self.treasurer = self.person("treasurer@example.com", system_role="finance-officer")
        self.church_number = ReceivingNumber.objects.create(
            number="0772000111", account_name="AOG ZIMBABWE",
            in_use_from=timezone.now() - timedelta(days=30),
        )

    def person(self, email, *, event_role=None, system_role=None, region=None):
        user = User.objects.create_user(
            email=email, password="pw", full_name=email.split("@")[0].title(), region=region
        )
        if event_role:
            EventUserAssignment.objects.create(
                event=self.event, user=user, role=Role.objects.get(slug=event_role)
            )
        if system_role:
            UserRole.objects.create(user=user, role=Role.objects.get(slug=system_role))
        forget(user)
        return user

    def as_(self, user):
        _token, plain = AccessToken.objects.issue(user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {plain}")

    def url(self, name, **kwargs):
        return reverse(name, kwargs={"event_id": self.event.pk, **kwargs})

    def capture(self, txn="MP261222.1015.A12345", registrations=None, **extra):
        self.as_(extra.pop("by", self.organiser))
        body = {
            "references": [r.reference for r in (registrations or self.family)],
            "method": "ecocash",
            "ecocash_txn": txn,
            "payer_phone": "0773 555 666",
            **extra,
        }
        return self.client.post(self.url("events:payment-list"), body, format="json")

    def verify(self, *references, by=None, note=""):
        self.as_(by or self.treasurer)
        return self.client.post(
            self.url("events:payment-verify"),
            {"references": list(references), "note": note},
            format="json",
        )


class CaptureTests(MoneyCase):
    def test_a_captured_payment_waits_and_confirms_nobody(self):
        response = self.capture()
        self.assertEqual(response.status_code, 201, response.data)
        payment = Payment.objects.get()
        self.assertEqual(payment.method, Payment.Method.ECOCASH)
        self.assertEqual(payment.status, Payment.Status.PENDING)
        self.assertIsNone(payment.receipt_no)
        self.assertTrue(response.data["needs_verification"])
        for registration in self.family:
            registration.refresh_from_db()
            self.assertEqual(registration.status, Registration.Status.PENDING)

    def test_the_number_it_went_to_and_who_captured_it_are_kept(self):
        self.capture()
        payment = Payment.objects.get()
        self.assertEqual(payment.paid_to, "+263772000111")
        self.assertEqual(payment.receiving_number, self.church_number)
        self.assertEqual(payment.recorded_by, self.organiser)
        self.assertEqual(payment.payer_phone, "+263773555666")
        entry = AuditLog.objects.get(action="payments.record_ecocash")
        self.assertIn("MP261222.1015.A12345", entry.summary)
        self.assertIn("Organiser", entry.summary)

    def test_the_id_is_tidied_as_typed_off_a_phone(self):
        self.capture(txn=" mp261222.1015. a12345 ")
        self.assertEqual(Payment.objects.get().ecocash_txn, "MP261222.1015.A12345")

    def test_rubbish_is_not_an_id(self):
        response = self.capture(txn="hello!")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["code"], "ecocash_txn")

    def test_an_id_is_required(self):
        response = self.capture(txn="")
        self.assertEqual(response.status_code, 400)
        self.assertIn("ecocash_txn", response.data)

    def test_one_transaction_pays_once_whoever_types_it(self):
        self.capture()
        other = make_contact("Ruth Banda", "0779999999")
        theirs = make_registration(self.event, self.categories["Adult"],
                                   make_attendee(other, "Ruth Banda"))
        response = self.capture(registrations=[theirs])
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["code"], "duplicate_txn")
        self.assertIn("Organiser", response.data["detail"])
        self.assertEqual(Payment.objects.count(), 1)

    def test_waiting_ecocash_blocks_a_second_payment_for_the_same_people(self):
        self.capture()
        self.as_(self.organiser)
        response = self.client.post(
            self.url("events:payment-list"),
            {"references": [r.reference for r in self.family]},
            format="json",
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["code"], "awaiting_verification")

    def test_without_a_number_there_is_nothing_to_check_against(self):
        ReceivingNumber.objects.all().delete()
        response = self.capture()
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["code"], "no_number")
        self.assertFalse(Payment.objects.exists())

    def test_a_gate_helper_cannot_capture_money(self):
        gate = self.person("gate@example.com", event_role="gate")
        self.assertEqual(self.capture(by=gate).status_code, 403)


class VerifyTests(MoneyCase):
    def test_the_treasurer_settles_it_and_it_gets_a_receipt(self):
        self.capture()
        payment = Payment.objects.get()
        response = self.verify(payment.reference, note="On statement 22 Dec")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["verified"]), 1, response.data)

        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.PAID)
        self.assertEqual(payment.verified_by, self.treasurer)
        self.assertEqual(payment.receipt_no, "NYC26-R0001")
        for registration in self.family:
            registration.refresh_from_db()
            self.assertEqual(registration.status, Registration.Status.CONFIRMED)
        entry = AuditLog.objects.get(action="payments.verify")
        self.assertIn("Treasurer", entry.summary)
        self.assertIn("On statement 22 Dec", entry.summary)

    def test_whoever_captured_it_cannot_check_it(self):
        both = self.person("both@example.com", event_role="event-treasurer")
        self.capture(by=both)
        payment = Payment.objects.get()
        response = self.verify(payment.reference, by=both)
        self.assertEqual(response.data["verified"], [])
        self.assertEqual(response.data["refused"][0]["code"], "two_person")
        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.PENDING)

    def test_an_organiser_cannot_verify(self):
        self.capture()
        response = self.verify(Payment.objects.get().reference, by=self.organiser)
        self.assertEqual(response.status_code, 403)

    def test_verifying_twice_changes_nothing(self):
        self.capture()
        reference = Payment.objects.get().reference
        self.verify(reference)
        again = self.verify(reference)
        self.assertEqual(again.data["refused"][0]["code"], "nothing_to_verify")
        self.assertEqual(AuditLog.objects.filter(action="payments.verify").count(), 1)

    def test_rejecting_fails_it_and_frees_the_id(self):
        self.capture(txn="MP1.TYPO.99")
        payment = Payment.objects.get()
        self.as_(self.treasurer)
        url = reverse("payments:reject", kwargs={"reference": payment.reference})

        self.assertEqual(self.client.post(url, {"reason": ""}, format="json").status_code, 409)
        response = self.client.post(url, {"reason": "Not on the statement"}, format="json")
        self.assertEqual(response.status_code, 200, response.data)

        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.FAILED)
        self.assertIsNone(payment.ecocash_txn)
        self.assertIn("MP1.TYPO.99", payment.verify_note)
        self.assertTrue(payment.transactions.filter(payload__transaction_id="MP1.TYPO.99").exists())
        entry = AuditLog.objects.get(action="payments.reject")
        self.assertIn("Not on the statement", entry.summary)

        # The registrations owe again, and the right ID can now be captured.
        self.family[0].refresh_from_db()
        self.assertEqual(self.family[0].payment_status, Registration.PaymentStatus.FAILED)
        self.assertEqual(self.capture(txn="MP1.TYPO.99").status_code, 201)


class CashHandoverTests(MoneyCase):
    def take_cash(self, registrations=None):
        self.as_(self.organiser)
        return self.client.post(
            self.url("events:payment-list"),
            {"references": [r.reference for r in (registrations or self.family)]},
            format="json",
        )

    def test_cash_confirms_at_once_and_waits_for_the_treasurer(self):
        response = self.take_cash()
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["receipt_no"], "NYC26-R0001")
        self.assertTrue(response.data["needs_verification"])

        listing = self.client.get(self.url("events:payment-list")).data
        self.assertEqual(listing["waiting"], {"ecocash": 0, "cash": 1})

        self.verify(response.data["reference"])
        payment = Payment.objects.get()
        self.assertEqual(payment.verified_by, self.treasurer)
        self.assertEqual(payment.status, Payment.Status.PAID)
        self.as_(self.organiser)
        self.assertEqual(self.client.get(self.url("events:payment-list")).data["waiting"]["cash"], 0)

    def test_receipts_count_up_per_event_and_survive_a_refund(self):
        first = self.take_cash(self.family[:1]).data
        second = self.take_cash(self.family[1:]).data
        self.assertEqual([first["receipt_no"], second["receipt_no"]],
                         ["NYC26-R0001", "NYC26-R0002"])

        other, other_categories = priced_event(code="WS26", name="Winter School")
        payment = Payment.objects.get(reference=first["reference"])
        payment.refund("returned")
        payment.refresh_from_db()
        self.assertEqual(payment.receipt_no, "NYC26-R0001")

        theirs = make_registration(other, other_categories["Adult"],
                                   make_attendee(self.contact, "Jane Doe"))
        foreign = Payment.objects.create(event=other, contact=self.contact, amount=20,
                                         method=Payment.Method.CASH)
        foreign.items.create(registration=theirs, amount=20)
        foreign.mark_paid()
        self.assertEqual(foreign.receipt_no, "WS26-R0001")

    def test_a_waiver_is_not_a_receipt(self):
        waived = Payment.objects.create(event=self.event, contact=self.contact, amount=0,
                                        method=Payment.Method.WAIVED)
        waived.mark_paid()
        self.assertIsNone(waived.receipt_no)


class NumberTests(MoneyCase):
    def test_a_new_number_does_not_rewrite_old_payments(self):
        self.capture()
        ReceivingNumber.objects.create(number="0783000222", account_name="AOG ZIM EVENTS")
        payment = Payment.objects.get()
        self.assertEqual(payment.paid_to, "+263772000111")
        self.assertEqual(ReceivingNumber.in_force(self.event).number, "+263783000222")

    def test_a_number_from_next_week_is_not_in_force_yet(self):
        ReceivingNumber.objects.create(number="0783000222", account_name="LATER",
                                       in_use_from=timezone.now() + timedelta(days=7))
        self.assertEqual(ReceivingNumber.in_force(self.event), self.church_number)

    def test_an_events_own_number_comes_first(self):
        own = ReceivingNumber.objects.create(event=self.event, number="0712345678",
                                             account_name="NYC TREASURER")
        self.assertEqual(ReceivingNumber.in_force(self.event), own)
        other, _ = priced_event(code="WS26", name="Winter School")
        self.assertEqual(ReceivingNumber.in_force(other), self.church_number)

    def test_the_event_treasurer_sets_the_events_number_not_the_churchs(self):
        mine = self.person("et@example.com", event_role="event-treasurer")
        self.as_(mine)
        url = self.url("events:ecocash-numbers")
        body = {"number": "0712345678", "account_name": "NYC TREASURER"}

        self.assertEqual(
            self.client.post(url, {**body, "church_wide": True}, format="json").status_code, 403
        )
        response = self.client.post(url, body, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertFalse(response.data["church_wide"])
        listing = self.client.get(url).data
        self.assertEqual(listing["current"]["number"], "+263712345678")
        self.assertEqual(len(listing["history"]), 2)
        self.assertTrue(AuditLog.objects.filter(action="payments.ecocash_number").exists())

    def test_the_overall_treasurer_sets_the_churchs(self):
        self.as_(self.treasurer)
        response = self.client.post(
            self.url("events:ecocash-numbers"),
            {"number": "0783000222", "account_name": "AOG ZIMBABWE", "church_wide": True},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertTrue(response.data["church_wide"])

    def test_an_organiser_cannot_change_where_money_goes(self):
        self.as_(self.organiser)
        response = self.client.post(
            self.url("events:ecocash-numbers"),
            {"number": "0783000222", "account_name": "ME"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_members_are_told_the_number_and_the_name(self):
        self.client.credentials()
        response = self.client.get(
            reverse("events:public-detail", kwargs={"slug": self.event.slug})
        )
        self.assertEqual(
            response.data["ecocash"],
            {"number": "+263772000111", "account_name": "AOG ZIMBABWE"},
        )


class DocumentTests(MoneyCase):
    def test_the_treasurers_report_is_recorded_and_carries_its_entry(self):
        self.capture()
        self.verify(Payment.objects.get().reference)
        self.as_(self.treasurer)
        response = self.client.get(self.url("events:treasurer-report"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertTrue(response.content.startswith(b"%PDF"))
        entry = AuditLog.objects.get(action="reports.treasurer")
        self.assertIn(f"-{entry.seq}.pdf", response["Content-Disposition"])

    def test_an_organiser_cannot_produce_the_treasurers_report(self):
        self.as_(self.organiser)
        self.assertEqual(self.client.get(self.url("events:treasurer-report")).status_code, 403)

    def test_the_payments_spreadsheet_opens_and_lists_the_money(self):
        from openpyxl import load_workbook

        self.capture()
        self.as_(self.organiser)
        response = self.client.get(self.url("events:payment-export"))
        self.assertEqual(response.status_code, 200)
        sheet = load_workbook(BytesIO(response.content)).active
        entry = AuditLog.objects.get(action="reports.export")
        self.assertIn(f"#{entry.seq}", sheet["A3"].value)
        self.assertEqual(sheet["A5"].value, "Receipt")
        self.assertEqual(sheet["I6"].value, "MP261222.1015.A12345")

    def test_no_entry_no_document(self):
        self.as_(self.treasurer)
        with patch("audit.record.append", side_effect=RuntimeError("database away")):
            response = self.client.get(self.url("events:treasurer-report"))
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.data["code"], "not_recorded")
