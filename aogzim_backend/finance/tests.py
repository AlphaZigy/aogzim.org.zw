"""
The event's books.

What must hold however the screens change: two people for every count and
every commitment, never paying past what was approved, nothing deleted, a
retried submission recorded once, every tender kept apart, and nobody
reaching an event or a power their role does not give them.
"""

import datetime
import uuid
from decimal import Decimal
from io import StringIO

from django.core.management import call_command
from django.test import override_settings
from django.urls import reverse

from accounts.access import forget
from accounts.models import AccessToken, Role, User, UserRole
from audit.models import AuditLog
from common.factories import make_contact, priced_event
from common.testing import ApiTestCase
from events.models import EventUserAssignment
from payments.models import Payment

from .models import BudgetLine, Collection, Donation, Payout

TODAY = datetime.date(2026, 12, 20)


class BooksCase(ApiTestCase):
    def setUp(self):
        super().setUp()
        call_command("seed_rbac", stdout=StringIO())
        self.event, _ = priced_event(code="NYC26", name="NYC 2026")
        self.other_event, _ = priced_event(code="WS26", name="Winter School")
        # The events team records collections and proposes spending; only a
        # treasurer verifies, approves and pays.
        self.coordinator = self.events_team("coord@example.com")
        self.treasurer = self.staff("treasurer@example.com", "event-treasurer")
        self.second_treasurer = self.staff("treasurer2@example.com", "event-treasurer")
        self.gate = self.staff("gate@example.com", "gate")

    def staff(self, email, event_role, event=None):
        user = User.objects.create_user(
            email=email, password="pw", full_name=email.split("@")[0].title()
        )
        EventUserAssignment.objects.create(
            event=event or self.event, user=user, role=Role.objects.get(slug=event_role)
        )
        forget(user)
        return user

    def events_team(self, email):
        user = User.objects.create_user(email=email, password="pw", full_name=email.split("@")[0].title())
        UserRole.objects.create(user=user, role=Role.objects.get(slug="events-team"))
        forget(user)
        return user

    def as_(self, user):
        _token, plain = AccessToken.objects.issue(user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {plain}")

    def url(self, name, event=None, **kwargs):
        return reverse(
            f"events:{name}", kwargs={"event_id": (event or self.event).pk, **kwargs}
        )

    def post(self, name, body=None, expect=None, **kwargs):
        response = self.client.post(self.url(name, **kwargs), body or {}, format="json")
        if expect is not None:
            self.assertEqual(response.status_code, expect, getattr(response, "data", None))
        return response

    def collection(self, amounts=None, **extra):
        body = {
            "day": str(TODAY),
            "session": "morning",
            "kind": "freewill",
            "amounts": amounts or {"USD": "120.00", "ZAR": "350.00"},
            **extra,
        }
        return self.post("finance-collections", body)

    def line(self, **extra):
        body = {
            "category": "catering",
            "description": "Rice",
            "quantity": "20",
            "unit": "kg",
            "unit_cost": "1.50",
            "tender": "USD",
            **extra,
        }
        return self.post("finance-budget", body)

    def approved_line(self, **extra):
        self.as_(self.coordinator)
        line_id = self.line(**extra).data["id"]
        self.as_(self.treasurer)
        self.post("finance-line-decide", {"approve": True}, expect=200, pk=line_id)
        return line_id

    def payout(self, line_id, amount, **extra):
        body = {
            "amount": amount,
            "method": "cash",
            "paid_to": "Mrs Moyo",
            "paid_on": str(TODAY),
            **extra,
        }
        return self.post("finance-payouts", body, pk=line_id)


# ------------------------------------------------------------------- access --


class AccessTests(BooksCase):
    def test_the_gate_cannot_see_the_books(self):
        self.as_(self.gate)
        self.assertEqual(self.client.get(self.url("finance-collections")).status_code, 403)
        self.assertEqual(self.client.get(self.url("finance-budget")).status_code, 403)

    def test_the_events_team_records_and_proposes_but_cannot_approve_or_verify(self):
        self.as_(self.coordinator)
        self.assertEqual(self.collection().status_code, 201)
        line_id = self.line().data["id"]
        self.post("finance-line-decide", {"approve": True}, expect=403, pk=line_id)
        collection_id = Collection.objects.get().pk
        self.post("finance-collection-verify", expect=403, pk=collection_id)

    def test_the_summary_needs_financial_reports(self):
        self.as_(self.staff("org@example.com", "event-administrator"))
        self.assertEqual(self.client.get(self.url("finance-summary")).status_code, 403)
        for user in (self.treasurer, self.coordinator):
            self.as_(user)
            self.assertEqual(self.client.get(self.url("finance-summary")).status_code, 200)

    def test_an_organiser_does_not_see_the_books(self):
        self.as_(self.staff("org@example.com", "event-administrator"))
        self.assertEqual(self.client.get(self.url("finance-collections")).status_code, 403)

    def test_a_treasurer_of_one_event_cannot_touch_another(self):
        self.as_(self.treasurer)
        response = self.client.get(self.url("finance-collections", event=self.other_event))
        self.assertEqual(response.status_code, 403)

    def test_an_entry_from_another_event_is_not_found(self):
        self.as_(self.coordinator)
        response = self.client.post(
            self.url("finance-collections", event=self.other_event),
            {"day": str(TODAY), "session": "morning", "kind": "tithes", "amounts": {"USD": "5"}},
            format="json",
        )
        self.as_(self.treasurer)
        self.post("finance-collection-verify", expect=404, pk=response.data["id"])

    def test_the_overall_treasurer_reaches_every_event(self):
        overall = User.objects.create_user(email="overall@example.com", password="pw", full_name="Overall")
        UserRole.objects.create(user=overall, role=Role.objects.get(slug="finance-officer"))
        forget(overall)
        self.as_(overall)
        for event in (self.event, self.other_event):
            self.assertEqual(self.client.get(self.url("finance-summary", event=event)).status_code, 200)

    def test_meta_lists_the_configured_tenders(self):
        self.as_(self.coordinator)
        tenders = [t["value"] for t in self.client.get(self.url("finance-meta")).data["tenders"]]
        self.assertEqual(tenders, ["USD", "ZAR", "ZWG"])


# -------------------------------------------------------------- collections --


class CollectionTests(BooksCase):
    def setUp(self):
        super().setUp()
        self.as_(self.treasurer)

    def test_amounts_are_kept_per_tender(self):
        response = self.collection({"USD": "120", "ZAR": "350", "ZWG": None})
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(
            {a["tender"]: a["amount"] for a in response.data["amounts"]},
            {"USD": "120.00", "ZAR": "350.00"},
        )

    def test_at_least_one_amount_is_needed(self):
        response = self.collection({"USD": "0"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], "amount")

    def test_an_unknown_tender_is_refused(self):
        response = self.collection({"GBP": "10"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], "tender")

    def test_a_retried_submission_is_recorded_once(self):
        client_id = str(uuid.uuid4())
        self.assertEqual(self.collection(client_id=client_id).status_code, 201)
        again = self.collection(client_id=client_id)
        self.assertEqual(again.status_code, 200)
        self.assertEqual(Collection.objects.count(), 1)
        self.assertEqual(AuditLog.objects.filter(action="finance.collection").count(), 1)

    def test_whoever_recorded_it_cannot_verify_it(self):
        collection_id = self.collection().data["id"]
        response = self.post("finance-collection-verify", pk=collection_id)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], "two_person")

        self.as_(self.second_treasurer)
        verified = self.post("finance-collection-verify", expect=200, pk=collection_id)
        self.assertTrue(verified.data["verified"])
        self.assertEqual(verified.data["verified_by"], "Treasurer2")

    @override_settings(FINANCE_TWO_PERSON=False)
    def test_the_two_person_rule_can_be_turned_off(self):
        collection_id = self.collection().data["id"]
        self.post("finance-collection-verify", expect=200, pk=collection_id)

    def test_it_cannot_be_verified_twice(self):
        collection_id = self.collection().data["id"]
        self.as_(self.second_treasurer)
        self.post("finance-collection-verify", expect=200, pk=collection_id)
        self.assertEqual(self.post("finance-collection-verify", pk=collection_id).data["code"], "verified")

    def test_voiding_needs_a_reason_and_keeps_the_row(self):
        collection_id = self.collection().data["id"]
        self.post("finance-collection-void", {"reason": ""}, expect=400, pk=collection_id)
        voided = self.post(
            "finance-collection-void", {"reason": "Counted twice"}, expect=200, pk=collection_id
        )
        self.assertTrue(voided.data["voided"])
        self.assertEqual(Collection.objects.count(), 1)
        self.as_(self.second_treasurer)
        self.assertEqual(self.post("finance-collection-verify", pk=collection_id).data["code"], "void")


# ---------------------------------------------------------------- donations --


class DonationTests(BooksCase):
    def setUp(self):
        super().setUp()
        self.as_(self.coordinator)

    def give(self, event=None, **extra):
        body = {
            "kind": "money",
            "donor_name": "Mr Ncube",
            "description": "Cash",
            "amount": "50",
            "tender": "USD",
            **extra,
        }
        return self.client.post(self.url("finance-donations", event=event), body, format="json")

    def test_receipts_are_numbered_per_event(self):
        self.assertEqual(self.give().data["receipt_no"], "NYC26-D0001")
        self.assertEqual(self.give().data["receipt_no"], "NYC26-D0002")
        self.assertEqual(self.give(event=self.other_event).data["receipt_no"], "WS26-D0001")

    def test_a_voided_donation_keeps_its_number(self):
        first = self.give().data
        self.as_(self.treasurer)
        self.post("finance-donation-void", {"reason": "Wrong giver"}, expect=200, pk=first["id"])
        self.as_(self.coordinator)
        self.assertEqual(self.give().data["receipt_no"], "NYC26-D0002")

    def test_money_needs_an_amount(self):
        response = self.give(amount=None)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], "amount")

    def test_goods_need_no_value(self):
        response = self.give(kind="goods", description="20 × 10 kg rice", amount=None, tender="")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertIsNone(response.data["amount"])

    def test_a_retried_donation_is_one_receipt(self):
        client_id = str(uuid.uuid4())
        self.give(client_id=client_id)
        self.assertEqual(self.give(client_id=client_id).status_code, 200)
        self.assertEqual(Donation.objects.count(), 1)

    def test_the_events_team_cannot_void(self):
        donation_id = self.give().data["id"]
        self.post("finance-donation-void", {"reason": "x"}, expect=403, pk=donation_id)


# ------------------------------------------------------------------- budget --


class BudgetTests(BooksCase):
    def test_the_amount_is_quantity_times_cost(self):
        self.as_(self.coordinator)
        line = self.line(quantity="20", unit_cost="1.55").data
        self.assertEqual(line["amount"], "31.00")
        self.assertEqual(line["status"], "proposed")

    def test_a_waiting_line_can_be_changed_and_the_change_is_audited(self):
        self.as_(self.coordinator)
        line_id = self.line().data["id"]
        response = self.client.patch(self.url("finance-line", pk=line_id), {"quantity": "30"}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["amount"], "45.00")
        entry = AuditLog.objects.get(action="finance.budget.update")
        self.assertEqual(entry.changes["quantity"], ["20.00", "30.00"])

    def test_an_approved_line_cannot_be_changed(self):
        line_id = self.approved_line()
        self.as_(self.coordinator)
        response = self.client.patch(self.url("finance-line", pk=line_id), {"unit_cost": "9"}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], "decided")

    def test_whoever_proposed_it_cannot_approve_it(self):
        self.as_(self.treasurer)
        line_id = self.line().data["id"]
        response = self.post("finance-line-decide", {"approve": True}, pk=line_id)
        self.assertEqual(response.data["code"], "two_person")

    def test_a_rejection_needs_a_reason(self):
        self.as_(self.coordinator)
        line_id = self.line().data["id"]
        self.as_(self.treasurer)
        self.assertEqual(
            self.post("finance-line-decide", {"approve": False}, pk=line_id).data["code"], "reason"
        )
        rejected = self.post(
            "finance-line-decide", {"approve": False, "note": "Already donated"}, expect=200, pk=line_id
        )
        self.assertEqual(rejected.data["status"], "rejected")

    def test_the_proposer_may_withdraw_their_own_waiting_line(self):
        self.as_(self.coordinator)
        line_id = self.line().data["id"]
        self.post("finance-line-void", {"reason": "Not needed"}, expect=200, pk=line_id)

    def test_someone_else_cannot_withdraw_it_without_approval_rights(self):
        other = self.events_team("coord2@example.com")
        self.as_(self.coordinator)
        line_id = self.line().data["id"]
        self.as_(other)
        self.post("finance-line-void", {"reason": "Mine now"}, expect=403, pk=line_id)


class PayoutTests(BooksCase):
    def test_a_proposed_line_cannot_be_paid(self):
        self.as_(self.coordinator)
        line_id = self.line().data["id"]
        self.as_(self.treasurer)
        self.assertEqual(self.payout(line_id, "10").data["code"], "not_approved")

    def test_payments_stop_at_the_approved_amount(self):
        line_id = self.approved_line()  # 20 kg × 1.50 = 30.00
        self.as_(self.treasurer)
        first = self.payout(line_id, "20")
        self.assertEqual(first.status_code, 201, first.data)
        self.assertEqual(first.data["remaining"], "10.00")
        over = self.payout(line_id, "10.01")
        self.assertEqual(over.status_code, 400)
        self.assertEqual(over.data["code"], "overpaid")
        self.assertEqual(self.payout(line_id, "10").data["remaining"], "0.00")

    def test_voiding_a_payment_frees_the_amount_again(self):
        line_id = self.approved_line()
        self.as_(self.treasurer)
        paid = self.payout(line_id, "30").data
        payout_id = paid["payouts"][0]["id"]
        freed = self.post("finance-payout-void", {"reason": "Wrong supplier"}, expect=200, pk=payout_id)
        self.assertEqual(freed.data["remaining"], "30.00")
        self.assertEqual(Payout.objects.count(), 1)

    def test_a_line_with_money_paid_cannot_be_voided(self):
        line_id = self.approved_line()
        self.as_(self.treasurer)
        self.payout(line_id, "5")
        response = self.post("finance-line-void", {"reason": "Oops"}, pk=line_id)
        self.assertEqual(response.data["code"], "paid")

    def test_a_retried_payment_is_paid_once(self):
        line_id = self.approved_line()
        self.as_(self.treasurer)
        client_id = str(uuid.uuid4())
        self.payout(line_id, "30", client_id=client_id)
        self.assertEqual(self.payout(line_id, "30", client_id=client_id).status_code, 200)
        self.assertEqual(Payout.objects.count(), 1)

    def test_a_coordinator_cannot_pay(self):
        line_id = self.approved_line()
        self.as_(self.coordinator)
        self.assertEqual(self.payout(line_id, "5").status_code, 403)


# ------------------------------------------------------------------ summary --


class SummaryTests(BooksCase):
    def test_everything_is_totalled_per_tender_and_never_converted(self):
        Payment.objects.create(
            event=self.event,
            contact=make_contact(),
            method=Payment.Method.CASH,
            status=Payment.Status.PAID,
            amount=Decimal("40"),
            currency="USD",
        )
        Payment.objects.create(
            event=self.event,
            contact=make_contact(phone="0779999999"),
            method=Payment.Method.WAIVED,
            status=Payment.Status.PAID,
            amount=Decimal("20"),
            currency="USD",
        )

        self.as_(self.coordinator)
        collection_id = self.collection({"USD": "100", "ZAR": "350"}).data["id"]
        self.collection({"USD": "999"}, kind="tithes")  # voided below
        self.client.post(
            self.url("finance-donations"),
            {"kind": "money", "donor_name": "A", "description": "Cash", "amount": "25", "tender": "ZAR"},
            format="json",
        )
        self.client.post(
            self.url("finance-donations"),
            {"kind": "goods", "donor_name": "B", "description": "Rice", "amount": "60", "tender": "USD"},
            format="json",
        )
        self.as_(self.treasurer)
        self.post("finance-collection-verify", expect=200, pk=collection_id)
        void_id = Collection.objects.get(kind="tithes").pk
        self.post("finance-collection-void", {"reason": "Test"}, expect=200, pk=void_id)

        line_id = self.approved_line()  # USD 30 approved
        self.as_(self.treasurer)
        self.payout(line_id, "12")
        self.as_(self.coordinator)
        self.line(description="Tents", quantity="1", unit_cost="80")  # proposed only

        self.as_(self.treasurer)
        data = self.client.get(self.url("finance-summary")).data
        rows = {row["tender"]: row for row in data["tenders"]}

        self.assertEqual(list(rows), ["USD", "ZAR"])
        usd, zar = rows["USD"], rows["ZAR"]
        self.assertEqual(usd["registrations"], "40.00")
        self.assertEqual(usd["collections_verified"], "100.00")
        self.assertEqual(usd["collections_unverified"], "0.00")
        self.assertEqual(usd["donations"], "0.00")
        self.assertEqual(usd["income"], "140.00")
        self.assertEqual(usd["budget_approved"], "30.00")
        self.assertEqual(usd["budget_proposed"], "80.00")
        self.assertEqual(usd["paid"], "12.00")
        self.assertEqual(usd["owing"], "18.00")
        self.assertEqual(usd["cash_position"], "128.00")
        self.assertEqual(zar["income"], "375.00")
        self.assertEqual(data["goods"]["count"], 1)
        self.assertEqual(data["goods"]["estimated"], [{"tender": "USD", "total": "60.00"}])
        self.assertEqual(data["waiting"], {"collections_to_verify": 0, "lines_to_decide": 1})
