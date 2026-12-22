"""
The end of an event: targets against actuals, closing the books, and the
close-out report.

What is being proved, because this is public money:

* the variance numbers are the same numbers the books and the treasurer's
  report show — one figure per tender, never converted;
* the books cannot be closed while anything is undecided;
* once closed, nothing about the event's money or registrations can change,
  by any route — the API, the services, or a direct save;
* only the system administrator can reopen, with a reason, and both acts are
  in the audit log;
* the close-out report is recorded before it is made and says whether its
  figures are final.
"""

from datetime import timedelta
from decimal import Decimal
from io import StringIO

from django.core.management import call_command
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from accounts.access import forget
from accounts.models import AccessToken, Role, User, UserRole
from audit.chain import verify as verify_chain
from audit.models import AuditLog
from common.factories import make_attendee, make_contact, make_registration, priced_event
from common.testing import ApiTestCase
from events.locks import BooksClosed
from events.models import EventUserAssignment
from finance import services as books
from finance.models import BudgetLine, Collection
from org.models import Region
from payments import services as payments
from payments.models import Payment, ReceivingNumber


class EventEndCase(ApiTestCase):
    def setUp(self):
        super().setUp()
        call_command("seed_rbac", stdout=StringIO())
        self.event, self.cats = priced_event(code="WS26", name="Winter School 2026")
        self.region = Region.objects.create(name="Masvingo")
        ReceivingNumber.objects.create(number="0772000111", account_name="AOG",
                                       in_use_from=timezone.now() - timedelta(days=5))
        self.organiser = self.person("org@example.com", event_role="event-administrator")
        self.treasurer = self.person("t@example.com", system_role="finance-officer")
        self.team = self.person("team@example.com", system_role="events-team")
        self.developer = User.objects.create_superuser(email="dev@example.com", password="pw",
                                                       full_name="Developer")
        self.people = [self.register(name, phone, cat) for name, phone, cat in [
            ("Tendai Moyo", "0771000001", "Adult"),
            ("Rudo Banda", "0771000002", "Youth"),
            ("Farai Dube", "0771000003", "Child"),
        ]]

    def person(self, email, *, event_role=None, system_role=None):
        user = User.objects.create_user(email=email, password="pw", full_name=email.split("@")[0].title())
        if event_role:
            EventUserAssignment.objects.create(event=self.event, user=user, role=Role.objects.get(slug=event_role))
        if system_role:
            UserRole.objects.create(user=user, role=Role.objects.get(slug=system_role))
        forget(user)
        return user

    def register(self, name, phone, category):
        return make_registration(self.event, self.cats[category],
                                 make_attendee(make_contact(name, phone), name), region=self.region)

    def as_(self, user):
        _token, plain = AccessToken.objects.issue(user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {plain}")

    def url(self, name, **kwargs):
        return reverse(name, kwargs={"event_id": self.event.pk, **kwargs})

    def finish_event(self):
        self.event.starts_on = timezone.localdate() - timedelta(days=3)
        self.event.ends_on = timezone.localdate() - timedelta(days=1)
        self.event.save()

    def run_the_event(self):
        """Fees in cash and EcoCash, a collection, a gift, spending — all checked."""
        cash = payments.record_cash(event=self.event, contact=self.people[0].contact,
                                    registrations=[self.people[0]], organiser=self.organiser)
        eco = payments.record_ecocash(event=self.event, contact=self.people[1].contact,
                                      registrations=[self.people[1]], organiser=self.organiser,
                                      txn="MP261222.0900.A1")
        payments.verify(cash, self.treasurer)
        payments.verify(eco, self.treasurer)
        collection, _new = books.record_collection(
            event=self.event, user=self.organiser, day=timezone.localdate(), session="morning",
            kind="freewill", amounts={"USD": Decimal("120.50"), "ZAR": Decimal("300")},
        )
        books.verify_collection(collection, self.treasurer)
        books.record_donation(event=self.event, user=self.organiser, kind="money",
                              donor_name="A Well-wisher", description="Towards food",
                              amount=Decimal("50"), tender="USD")
        line = books.propose_line(event=self.event, user=self.team, category="catering",
                                  description="Food for three days", unit_cost=Decimal("60"),
                                  tender="USD", quantity=Decimal("2"))
        books.decide_line(line, self.treasurer, approve=True)
        books.pay(line=line, user=self.treasurer, amount=Decimal("100"), method="cash",
                  paid_to="Masvingo Caterers", paid_on=timezone.localdate())
        books.set_target(event=self.event, tender="USD", income=Decimal("300"),
                         spend=Decimal("150"), user=self.team)
        return line


class TargetsAndVariance(EventEndCase):
    def test_variance_matches_the_books_per_tender(self):
        self.run_the_event()
        self.as_(self.treasurer)
        data = self.client.get(self.url("events:finance-targets")).json()["tenders"]
        usd = next(t for t in data if t["tender"] == "USD")
        zar = next(t for t in data if t["tender"] == "ZAR")
        # Received: 20 cash + 15 EcoCash + 120.50 collection + 50 gift = 205.50.
        self.assertEqual(usd["income"]["actual"], "205.50")
        # Projected adds the 10.00 the child's registration still owes.
        self.assertEqual(usd["income"]["projected"], "215.50")
        self.assertEqual(usd["income"]["target"], "300.00")
        self.assertEqual(usd["income"]["actual_vs_target"], "-94.50")
        self.assertEqual(usd["spend"]["projected"], "120.00")
        self.assertEqual(usd["spend"]["actual"], "100.00")
        self.assertEqual(usd["spend"]["actual_vs_projected"], "-20.00")
        self.assertEqual(usd["net"]["actual"], "105.50")
        # Rand stands alone: no target set, nothing converted into dollars.
        self.assertEqual(zar["income"]["actual"], "300.00")
        self.assertIsNone(zar["income"]["target"])
        summary = books.summary(self.event)
        self.assertEqual(next(t for t in summary["tenders"] if t["tender"] == "USD")["income"], "205.50")

    def test_setting_a_target_is_audited_and_needs_the_budget_right(self):
        self.as_(self.organiser)
        response = self.client.put(self.url("events:finance-targets"),
                                   {"tender": "USD", "income": "500", "spend": "400"}, format="json")
        self.assertEqual(response.status_code, 403)
        self.as_(self.team)
        response = self.client.put(self.url("events:finance-targets"),
                                   {"tender": "USD", "income": "500", "spend": "400"}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(AuditLog.objects.filter(action="finance.target").exists())
        response = self.client.put(self.url("events:finance-targets"),
                                   {"tender": "XYZ", "income": "1", "spend": "1"}, format="json")
        self.assertEqual(response.status_code, 400)


class ClosingTheBooks(EventEndCase):
    def close(self, user=None, note=""):
        self.as_(user or self.treasurer)
        return self.client.post(self.url("events:books-action", action="close"), {"note": note}, format="json")

    def test_closing_is_refused_while_anything_is_undecided(self):
        response = self.close()
        self.assertEqual(response.status_code, 409)
        self.assertIn("has not finished", response.json()["detail"])

        self.finish_event()
        payments.record_ecocash(event=self.event, contact=self.people[2].contact,
                                registrations=[self.people[2]], organiser=self.organiser, txn="MP1.2.3")
        payments.record_cash(event=self.event, contact=self.people[0].contact,
                             registrations=[self.people[0]], organiser=self.organiser)
        books.record_collection(event=self.event, user=self.organiser, day=timezone.localdate(),
                                session="morning", kind="freewill", amounts={"USD": Decimal("5")})
        books.propose_line(event=self.event, user=self.team, category="other", description="Chairs",
                           unit_cost=Decimal("10"), tender="USD")
        state = self.client.get(self.url("events:books")).json()
        self.assertEqual(len(state["blocking"]), 4)
        self.assertEqual(self.close().status_code, 409)

    def test_only_the_treasurer_closes(self):
        self.finish_event()
        self.assertEqual(self.close(self.organiser).status_code, 403)
        self.assertEqual(self.close(self.team).status_code, 403)
        self.assertEqual(self.close().status_code, 200)

    def test_closed_books_refuse_every_change(self):
        line = self.run_the_event()
        self.finish_event()
        response = self.close(note="All checked against the bank and EcoCash statements.")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(response.json()["closed"])

        # Through the API: a 409 that says why.
        self.as_(self.organiser)
        response = self.client.post(
            self.url("events:payment-list"),
            {"references": [self.people[2].reference], "method": "cash"}, format="json",
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["code"], "books_closed")
        self.assertIn("closed by T", response.json()["detail"])

        response = self.client.post(
            reverse("registrations:corrections", kwargs={"reference": self.people[0].reference}),
            {"attendee_name": "Tendai Moyo-Ncube", "reason": "Spelling"}, format="json",
        )
        self.assertEqual(response.status_code, 409)

        # Through the services, and a plain save: refused all the same.
        with self.assertRaises(BooksClosed):
            books.pay(line=line, user=self.treasurer, amount=Decimal("5"), method="cash",
                      paid_to="X", paid_on=timezone.localdate())
        with self.assertRaises(BooksClosed):
            books.set_target(event=self.event, tender="USD", income=Decimal("1"), spend=Decimal("1"),
                             user=self.team)
        payment = Payment.objects.filter(event=self.event).first()
        original = payment.amount
        payment.amount = Decimal("1")
        with self.assertRaises(BooksClosed):
            payment.save()
        # Django deletes inside a transaction of its own; a savepoint keeps the
        # refusal from spoiling the test's transaction.
        with self.assertRaises(BooksClosed), transaction.atomic():
            Collection.objects.filter(event=self.event).first().delete()

        # Nothing moved.
        self.assertEqual(Payment.objects.get(pk=payment.pk).amount, original)
        self.assertEqual(BudgetLine.objects.get(pk=line.pk).payouts.count(), 1)

    def test_only_the_developer_reopens_with_a_reason(self):
        self.finish_event()
        self.close()
        self.as_(self.treasurer)
        response = self.client.post(self.url("events:books-action", action="reopen"), {"reason": "x"}, format="json")
        self.assertEqual(response.status_code, 403)
        self.as_(self.developer)
        response = self.client.post(self.url("events:books-action", action="reopen"), {"reason": ""}, format="json")
        self.assertEqual(response.status_code, 409)
        response = self.client.post(self.url("events:books-action", action="reopen"),
                                    {"reason": "A refund the bank sent after closing."}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["closed"])
        actions = list(
            AuditLog.objects.filter(action__startswith="finance.books").order_by("seq").values_list("action", flat=True)
        )
        self.assertEqual(actions, ["finance.books.close", "finance.books.reopen"])
        self.assertIn("A refund the bank sent", AuditLog.objects.get(action="finance.books.reopen").summary)
        self.assertTrue(verify_chain().ok)
        # Open again: changes go through.
        payments.record_cash(event=self.event, contact=self.people[2].contact,
                             registrations=[self.people[2]], organiser=self.organiser)

    def test_restoring_a_backup_is_not_blocked(self):
        """loaddata saves raw rows; a restore must put back exactly what was there."""
        self.finish_event()
        self.close()
        payment = Payment(event=self.event, contact=self.people[0].contact, amount=Decimal("1"),
                          currency="USD", reference="RESTORED", created_at=timezone.now(),
                          updated_at=timezone.now())
        payment.save_base(raw=True)
        self.assertTrue(Payment.objects.filter(reference="RESTORED").exists())


class ReviewAndReport(EventEndCase):
    def test_who_writes_which_notes(self):
        url = self.url("events:review")
        self.as_(self.treasurer)
        self.assertEqual(self.client.patch(url, {"lessons": "x"}, format="json").status_code, 403)
        response = self.client.patch(url, {"actual_vs_projected": "Catering came in under."}, format="json")
        self.assertEqual(response.status_code, 200)
        self.as_(self.team)
        response = self.client.patch(url, {"lessons": "Book buses earlier.", "went_well": "Worship."},
                                     format="json")
        self.assertEqual(response.status_code, 200)
        data = self.client.get(url).json()
        self.assertEqual(data["actual_vs_projected"], "Catering came in under.")
        self.assertEqual(data["lessons"], "Book buses earlier.")
        self.assertEqual(AuditLog.objects.filter(action="events.review").count(), 2)
        # Notes can still be written after the books close.
        self.finish_event()
        self.as_(self.treasurer)
        self.client.post(self.url("events:books-action", action="close"), {}, format="json")
        self.as_(self.team)
        self.assertEqual(self.client.patch(url, {"recommendations": "Two gates."}, format="json").status_code, 200)

    def test_closeout_report_is_recorded_and_marked_draft_or_final(self):
        self.run_the_event()
        self.as_(self.organiser)
        self.assertEqual(self.client.get(self.url("events:closeout")).status_code, 403)
        self.as_(self.treasurer)
        response = self.client.get(self.url("events:closeout"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertTrue(response.content.startswith(b"%PDF"))
        entry = AuditLog.objects.filter(action="reports.closeout").latest("seq")
        self.assertIn(f"-close-out-{entry.seq}.pdf", response["Content-Disposition"])
        self.assertFalse(entry.changes["books_closed"])

        self.finish_event()
        self.client.post(self.url("events:books-action", action="close"), {}, format="json")
        self.client.get(self.url("events:closeout"))
        self.assertTrue(AuditLog.objects.filter(action="reports.closeout").latest("seq").changes["books_closed"])

    def test_work_says_when_the_books_are_closed(self):
        self.finish_event()
        self.as_(self.treasurer)
        work = self.client.get(self.url("events:event-work")).json()
        self.assertTrue(work["can"]["close_books"])
        self.assertTrue(work["has_ended"])
        self.assertFalse(work["books_closed"])
        self.client.post(self.url("events:books-action", action="close"), {}, format="json")
        self.assertTrue(self.client.get(self.url("events:event-work")).json()["books_closed"])
