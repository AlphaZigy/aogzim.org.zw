"""
The planning timeline: slack, the critical path, contradictions in the plan,
and templates.
"""

from datetime import timedelta
from io import StringIO

from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from accounts.access import forget
from accounts.models import AccessToken, Role, User, UserRole
from audit.models import AuditLog
from common.factories import make_event
from common.testing import ApiTestCase
from events.models import EventUserAssignment
from programme.models import PlanTemplate, Task
from programme.planning import timeline


class PlanningCase(ApiTestCase):
    def setUp(self):
        super().setUp()
        call_command("seed_rbac", stdout=StringIO())
        self.today = timezone.localdate()
        self.event = make_event(code="CAMP", name="Camp", starts_on=self.today + timedelta(days=30),
                                ends_on=self.today + timedelta(days=32))
        self.team = User.objects.create_user(email="team@example.com", password="pw", full_name="Team")
        UserRole.objects.create(user=self.team, role=Role.objects.get(slug="events-team"))
        self.organiser = User.objects.create_user(email="o@example.com", password="pw", full_name="Org")
        EventUserAssignment.objects.create(event=self.event, user=self.organiser,
                                           role=Role.objects.get(slug="event-administrator"))
        forget(self.team)
        forget(self.organiser)

    def day(self, offset):
        return self.today + timedelta(days=offset)

    def task(self, title, start, due, waits=(), **extra):
        task = Task.objects.create(event=self.event, title=title, assignee_name="Someone",
                                   starts_on=self.day(start) if start is not None else None,
                                   due_on=self.day(due) if due is not None else None, **extra)
        task.depends_on.set(waits)
        return task

    def as_(self, user):
        _token, plain = AccessToken.objects.issue(user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {plain}")

    def url(self, name, **kwargs):
        return reverse(f"events:{name}", kwargs={"event_id": self.event.pk, **kwargs})


class Timeline(PlanningCase):
    def rows(self):
        return {row["title"]: row for row in timeline(self.event)["tasks"]}

    def test_slack_and_the_critical_path(self):
        venue = self.task("Book venue", 0, 9)
        # Back to back: the programme can only start once the venue is booked,
        # and it runs right up to the day before the event.
        self.task("Programme", 10, 29, waits=[venue])
        self.task("Badges", 20, 22)
        rows = self.rows()
        self.assertEqual(rows["Programme"]["slack"], 0)
        self.assertTrue(rows["Programme"]["critical"])
        self.assertEqual(rows["Book venue"]["slack"], 0)
        self.assertTrue(rows["Book venue"]["critical"])
        # Badges can slip a week before it touches the event.
        self.assertEqual(rows["Badges"]["slack"], 7)
        self.assertFalse(rows["Badges"]["critical"])

    def test_a_plan_that_does_not_fit_says_so(self):
        venue = self.task("Book venue", 0, 12)
        self.task("Programme", 10, 29, waits=[venue])
        rows = self.rows()
        self.assertIn("Starts before “Book venue” is due.", rows["Programme"]["problems"])
        self.assertEqual(rows["Book venue"]["slack"], -3)
        self.assertIn("Due 3 days later than the plan allows.", rows["Book venue"]["problems"])

    def test_late_behind_and_after_the_event(self):
        self.task("Overdue", -10, -1)
        self.task("Halfway", -5, 4, progress=10)
        self.task("Close-out", 40, 45)
        rows = self.rows()
        self.assertTrue(rows["Overdue"]["late"])
        self.assertTrue(rows["Halfway"]["behind"])
        self.assertIsNone(rows["Close-out"]["slack"])  # after the event: not the run-up
        self.assertFalse(rows["Close-out"]["critical"])

    def test_waits_for_cannot_go_in_a_circle(self):
        first = self.task("First", 0, 5)
        second = self.task("Second", 6, 8, waits=[first])
        self.as_(self.team)
        response = self.client.patch(self.url("task", pk=first.pk), {"depends_on": [second.pk]}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("circle", str(response.json()))
        response = self.client.patch(self.url("task", pk=first.pk), {"depends_on": [first.pk]}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_start_after_due_is_refused(self):
        self.as_(self.team)
        response = self.client.post(self.url("tasks"), {
            "title": "Backwards", "assignee_name": "X",
            "starts_on": self.day(5).isoformat(), "due_on": self.day(2).isoformat(),
        }, format="json")
        self.assertEqual(response.status_code, 400)

    def test_the_timeline_endpoint_needs_only_programme_view(self):
        self.task("Book venue", 0, 9)
        self.as_(self.organiser)
        data = self.client.get(self.url("timeline")).json()
        self.assertEqual(data["counts"]["total"], 1)
        self.assertTrue(any(t["name"] == "Camp or convention" for t in data["templates"]))


class Templates(PlanningCase):
    def test_applying_the_starter_plan(self):
        template = PlanTemplate.objects.get(name="Camp or convention")
        self.as_(self.organiser)
        response = self.client.post(self.url("plan-apply"), {"template": template.pk}, format="json")
        self.assertEqual(response.status_code, 403)

        self.as_(self.team)
        response = self.client.post(self.url("plan-apply"), {"template": template.pk}, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["added"], template.items.count())
        venue = Task.objects.get(event=self.event, title="Book the venue")
        self.assertEqual(venue.due_on, self.event.starts_on - timedelta(days=90))
        self.assertEqual(
            list(Task.objects.get(event=self.event, title="Venue confirmed").depends_on.all()), [venue]
        )
        self.assertTrue(AuditLog.objects.filter(action="programme.plan.apply").exists())
        # The starter plan does not contradict itself.
        rows = timeline(self.event)["tasks"]
        self.assertEqual([r["title"] for r in rows if r["problems"]], [])

    def test_an_event_needs_dates_for_a_template(self):
        self.event.starts_on = None
        self.event.save()
        self.as_(self.team)
        template = PlanTemplate.objects.get(name="Camp or convention")
        response = self.client.post(self.url("plan-apply"), {"template": template.pk}, format="json")
        self.assertEqual(response.status_code, 409)

    def test_saving_a_plan_as_a_template_round_trips(self):
        venue = self.task("Book venue", 0, 9)
        self.task("Programme", 10, 29, waits=[venue])
        self.as_(self.team)
        response = self.client.post(self.url("plan-save"), {"name": "Youth camp"}, format="json")
        self.assertEqual(response.status_code, 201)
        template = PlanTemplate.objects.get(name="Youth camp")
        items = {i.title: i for i in template.items.all()}
        self.assertEqual(items["Book venue"].due_before, 21)
        self.assertEqual(items["Programme"].depends_on, [items["Book venue"].position])
        self.assertEqual(self.client.post(self.url("plan-save"), {"name": "youth camp"}, format="json").status_code, 409)
