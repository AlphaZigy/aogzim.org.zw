"""
Programme, tasks and minutes.

What must hold: the running order is saved and reordered as a whole, the
public sees the programme only once it is published, tasks go only to people
on the event's team and are ticked off by them, and every edit to minutes
keeps what it replaced.
"""

import datetime
from io import StringIO

from django.core.management import call_command
from django.urls import reverse

from accounts.access import forget
from accounts.models import AccessToken, Role, User, UserRole
from audit.models import AuditLog
from common.factories import priced_event
from common.testing import ApiTestCase
from events.models import EventUserAssignment
from org.models import Region

from .models import Session, Task

DAY = "2026-12-26"


class ProgrammeCase(ApiTestCase):
    def setUp(self):
        super().setUp()
        call_command("seed_rbac", stdout=StringIO())
        self.event, _ = priced_event(code="NYC26", name="NYC 2026")
        self.other_event, _ = priced_event(code="WS26", name="Winter School")
        # Secretary is a duty an events team member takes on, not separate access.
        self.secretary = self.events_team("sec@example.com")
        # An organiser: sees the programme, plans none of it.
        self.desk = self.staff("desk@example.com", "event-administrator")
        self.masvingo = Region.objects.create(name="Masvingo")
        self.as_(self.secretary)

    def staff(self, email, role, event=None):
        user = User.objects.create_user(email=email, password="pw", full_name=email.split("@")[0].title())
        EventUserAssignment.objects.create(event=event or self.event, user=user, role=Role.objects.get(slug=role))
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
        return reverse(f"events:{name}", kwargs={"event_id": (event or self.event).pk, **kwargs})

    def session(self, slots=None):
        body = {
            "day": DAY,
            "starts_at": "09:00",
            "title": "Morning service",
            "slots": slots
            or [
                {"role": "MC", "person": "Pastor Moyo", "region": self.masvingo.pk},
                {"role": "Speaker", "person": "Rev. Chikore"},
            ],
        }
        return self.client.post(self.url("sessions"), body, format="json")


class ProgrammeTests(ProgrammeCase):
    def test_a_session_keeps_its_running_order(self):
        response = self.session()
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual([s["role"] for s in response.data["slots"]], ["MC", "Speaker"])
        self.assertEqual(response.data["slots"][0]["region_name"], "Masvingo")

    def test_reordering_replaces_the_list_and_is_audited(self):
        session = self.session().data
        reordered = [
            {"role": "Speaker", "person": "Rev. Chikore"},
            {"role": "Choir", "person": "Masvingo youth"},
            {"role": "MC", "person": "Pastor Moyo"},
        ]
        response = self.client.patch(self.url("session", pk=session["id"]), {"slots": reordered}, format="json")
        self.assertEqual([s["role"] for s in response.data["slots"]], ["Speaker", "Choir", "MC"])
        self.assertTrue(AuditLog.objects.filter(action="programme.session.update").exists())

    def test_an_organiser_sees_the_programme_but_cannot_change_it(self):
        self.session()
        self.as_(self.desk)
        self.assertEqual(len(self.client.get(self.url("sessions")).data), 1)
        self.assertEqual(self.session().status_code, 403)

    def test_the_public_sees_it_only_once_published(self):
        self.session()
        public = reverse("events:public-programme", kwargs={"slug": self.event.slug})
        self.client.credentials()
        self.assertEqual(self.client.get(public).status_code, 404)
        self.as_(self.secretary)
        self.client.post(self.url("programme-publish"), {"published": True}, format="json")
        self.client.credentials()
        response = self.client.get(public)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["sessions"][0]["slots"][1]["person"], "Rev. Chikore")
        self.assertNotIn("notes", response.data["sessions"][0])


class TaskTests(ProgrammeCase):
    def task(self, **extra):
        body = {"title": "Collect the PA", "category": "technical", "assignee": self.desk.pk, **extra}
        return self.client.post(self.url("tasks"), body, format="json")

    def test_a_task_goes_to_someone_on_the_team(self):
        response = self.task()
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["who"], "Desk")

    def test_someone_off_the_team_cannot_be_given_a_task(self):
        outsider = self.staff("out@example.com", "gate", event=self.other_event)
        response = self.task(assignee=outsider.pk)
        self.assertEqual(response.status_code, 400)

    def test_a_helper_without_an_account_can_be_named(self):
        response = self.task(assignee=None, assignee_name="Brother Tawanda")
        self.assertEqual(response.data["who"], "Brother Tawanda")

    def test_somebody_must_be_doing_it(self):
        self.assertEqual(self.task(assignee=None).status_code, 400)

    def test_the_assignee_ticks_off_their_own_task_and_no_one_elses(self):
        mine = self.task().data["id"]
        theirs = self.task(assignee=self.secretary.pk).data["id"]
        self.as_(self.desk)
        self.assertEqual(self.client.post(self.url("task-done", pk=mine), {"done": True}, format="json").status_code, 200)
        self.assertIsNotNone(Task.objects.get(pk=mine).done_at)
        self.assertEqual(self.client.post(self.url("task-done", pk=theirs), {"done": True}, format="json").status_code, 403)
        mine_only = self.client.get(self.url("tasks") + "?mine=1").data
        self.assertEqual([t["id"] for t in mine_only], [mine])

    def test_an_organiser_cannot_create_tasks(self):
        self.as_(self.desk)
        self.assertEqual(self.task().status_code, 403)


class MinutesTests(ProgrammeCase):
    def test_action_points_link_back_and_edits_keep_the_old_text(self):
        meeting = self.client.post(
            self.url("meetings"),
            {"title": "Planning meeting", "held_on": "2026-12-01", "minutes": "Agreed the venue."},
            format="json",
        ).data
        self.client.post(
            self.url("tasks"),
            {"title": "Book the tents", "assignee": self.desk.pk, "meeting": meeting["id"]},
            format="json",
        )
        full = self.client.get(self.url("meeting", pk=meeting["id"])).data
        self.assertEqual([a["title"] for a in full["actions"]], ["Book the tents"])
        self.assertEqual(full["actions_open"], 1)

        self.client.patch(self.url("meeting", pk=meeting["id"]), {"minutes": "Agreed the venue and the date."}, format="json")
        entry = AuditLog.objects.get(action="programme.minutes.update")
        self.assertEqual(entry.changes["minutes"][0], "Agreed the venue.")
