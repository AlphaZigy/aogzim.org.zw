"""
The home screen's "what is mine to do": the numbers follow the same rules as
the screens behind them — a region organiser counts their own region, only a
treasurer is told what to check, and a gate helper sees no money at all.
"""

from datetime import timedelta
from io import StringIO

from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from accounts.access import forget
from accounts.models import AccessToken, Role, User, UserRole
from common.factories import make_attendee, make_contact, make_registration, priced_event
from common.testing import ApiTestCase
from events.models import EventUserAssignment
from org.models import Region
from payments.models import Payment, ReceivingNumber
from payments.services import record_cash, record_ecocash
from programme.models import Task


class WorkCase(ApiTestCase):
    def setUp(self):
        super().setUp()
        call_command("seed_rbac", stdout=StringIO())
        self.event, self.cats = priced_event(code="NYC26", name="NYC 2026")
        self.masvingo = Region.objects.create(name="Masvingo")
        self.gokwe = Region.objects.create(name="Gokwe")
        ReceivingNumber.objects.create(number="0772000111", account_name="AOG",
                                       in_use_from=timezone.now() - timedelta(days=1))

        self.organiser = self.person("org@example.com", event_role="ministry-organiser",
                                     region=self.masvingo)
        self.treasurer = self.person("t@example.com", system_role="finance-officer")
        self.gate = self.person("gate@example.com", event_role="gate")

        self.mine = [
            self.register("Tendai", "0771000001", self.masvingo),
            self.register("Rudo", "0771000002", self.masvingo),
        ]
        self.theirs = self.register("Farai", "0771000003", self.gokwe)

        record_cash(event=self.event, contact=self.mine[0].contact, registrations=[self.mine[0]],
                    organiser=self.organiser)
        record_ecocash(event=self.event, contact=self.theirs.contact, registrations=[self.theirs],
                       organiser=self.treasurer, txn="MP1.2.3456")

    def register(self, name, phone, region):
        return make_registration(self.event, self.cats["Adult"],
                                 make_attendee(make_contact(name, phone), name), region=region)

    def person(self, email, *, event_role=None, system_role=None, region=None):
        user = User.objects.create_user(email=email, password="pw",
                                        full_name=email.split("@")[0].title(), region=region)
        if event_role:
            EventUserAssignment.objects.create(event=self.event, user=user,
                                               role=Role.objects.get(slug=event_role))
        if system_role:
            UserRole.objects.create(user=user, role=Role.objects.get(slug=system_role))
        forget(user)
        return user

    def work(self, user, event=True):
        _token, plain = AccessToken.objects.issue(user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {plain}")
        if event:
            return self.client.get(reverse("events:event-work",
                                           kwargs={"event_id": self.event.pk})).data
        return self.client.get(reverse("events:my-work")).data


class WorkTests(WorkCase):
    def test_a_region_organiser_counts_their_own_people_and_cash(self):
        work = self.work(self.organiser)
        self.assertEqual(work["region"], "Masvingo")
        self.assertEqual(work["people"]["registered"], 2)
        self.assertEqual(work["people"]["unpaid"], 1)
        self.assertEqual(work["money"]["received"], {"USD": "20.00"})
        self.assertEqual(work["money"]["cash_i_hold"], {"count": 1, "total": {"USD": "20.00"}})
        self.assertEqual(work["money"]["ecocash_waiting"], 0)  # Gokwe's is not theirs
        self.assertFalse(work["can"]["verify"])
        self.assertIn("payments", work["sections"])
        self.assertNotIn("books", work["sections"])
        self.assertEqual(work["role"], "Organiser — own region")

    def test_the_treasurer_is_told_what_to_check(self):
        work = self.work(self.treasurer)
        self.assertIsNone(work["region"])
        self.assertEqual(work["people"]["registered"], 3)
        self.assertEqual(work["money"]["ecocash_waiting"], 1)
        self.assertEqual(work["money"]["cash_not_handed_in"], 1)
        self.assertTrue(work["can"]["verify"])
        self.assertIn("books", work["sections"])
        self.assertIn("books", work)

    def test_a_gate_helper_sees_the_gate_and_no_money(self):
        work = self.work(self.gate)
        self.assertNotIn("money", work)
        self.assertIn("gate", work)
        self.assertEqual(work["sections"], ["registrations", "checkin", "attendance", "badges",
                                            "settings"])
        self.assertFalse(work["can"]["record_payment"])

    def test_my_tasks_are_counted(self):
        Task.objects.create(event=self.event, title="Hire chairs", assignee=self.organiser,
                            due_on=timezone.localdate() - timedelta(days=1))
        self.assertEqual(self.work(self.organiser)["my_tasks"], {"open": 1, "overdue": 1})

    def test_home_lists_only_current_events_i_am_on(self):
        other, _ = priced_event(code="WS26", name="Winter School")
        old, _ = priced_event(code="OLD25", name="Old Camp")
        old.starts_on = old.ends_on = timezone.localdate() - timedelta(days=60)
        old.save()
        EventUserAssignment.objects.create(event=old, user=self.organiser,
                                           role=Role.objects.get(slug="ministry-organiser"))
        forget(self.organiser)

        names = [e["name"] for e in self.work(self.organiser, event=False)["events"]]
        self.assertEqual(names, ["NYC 2026"])
        names = [e["name"] for e in self.work(self.treasurer, event=False)["events"]]
        self.assertEqual(sorted(names), ["NYC 2026", "Winter School"])
        self.assertEqual(Payment.objects.count(), 2)

    def test_somebody_not_on_the_event_is_refused(self):
        stranger = self.person("x@example.com")
        _token, plain = AccessToken.objects.issue(stranger)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {plain}")
        response = self.client.get(reverse("events:event-work",
                                           kwargs={"event_id": self.event.pk}))
        self.assertEqual(response.status_code, 403)
