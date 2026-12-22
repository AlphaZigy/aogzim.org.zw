"""
Roles held per event, and the region limit.

The rules under test:

* a role on an event's team applies to that event and no other;
* an event role cannot carry organisation-wide powers such as creating users;
* the events team appoints anyone to an event, the treasurer included; anybody
  else can give no more than they hold on that event;
* a region-scoped role confines its holder to their own region, and a holder
  with no region on file is confined to nothing at all;
* somebody holding only an event role may still sign in.
"""

from io import StringIO

from django.core.management import call_command
from django.urls import reverse

from accounts.access import (
    cannot_grant,
    forget,
    has_permission,
    region_limit,
    visible_events,
)
from accounts.models import AccessToken, Permission, Role, User, UserRole
from accounts.views import Login
from common.factories import priced_event
from common.testing import ApiTestCase
from events.models import Event, EventUserAssignment
from org.models import Region


class EventRoleCase(ApiTestCase):
    def setUp(self):
        super().setUp()
        call_command("seed_rbac", stdout=StringIO())
        self.nyc, _ = priced_event(code="NYC26", name="NYC 2026")
        self.winter, _ = priced_event(code="WS26", name="Winter School 2026")
        self.masvingo = Region.objects.create(name="Masvingo")
        self.gokwe = Region.objects.create(name="Gokwe")

    def person(self, email, region=None):
        return User.objects.create_user(
            email=email, password="pw", full_name=email.split("@")[0].title(), region=region
        )

    def put_on(self, user, event, slug):
        EventUserAssignment.objects.create(
            event=event, user=user, role=Role.objects.get(slug=slug)
        )
        forget(user)

    def give(self, user, slug):
        UserRole.objects.create(user=user, role=Role.objects.get(slug=slug))
        forget(user)


class PerEventRoleTests(EventRoleCase):
    def test_a_role_applies_on_its_own_event_only(self):
        tinashe = self.person("tinashe@example.com")
        self.put_on(tinashe, self.nyc, "event-treasurer")
        self.put_on(tinashe, self.winter, "event-administrator")

        self.assertTrue(has_permission(tinashe, "reports.financial", self.nyc))
        self.assertFalse(has_permission(tinashe, "reports.financial", self.winter))
        self.assertTrue(has_permission(tinashe, "registrations.create", self.winter))

    def test_events_without_an_assignment_stay_invisible(self):
        tinashe = self.person("tinashe@example.com")
        self.put_on(tinashe, self.nyc, "event-administrator")

        self.assertEqual(
            list(visible_events(tinashe, Event.objects.all())), [self.nyc]
        )
        self.assertFalse(has_permission(tinashe, "events.view", self.winter))

    def test_an_event_role_cannot_carry_organisation_wide_powers(self):
        role = Role.objects.get(slug="event-administrator")
        role.permissions.add(Permission.objects.get(code="users.create"))
        tinashe = self.person("tinashe@example.com")
        self.put_on(tinashe, self.nyc, "event-administrator")

        self.assertFalse(has_permission(tinashe, "users.create"))

    def test_an_assignment_without_a_role_still_uses_the_persons_own_roles(self):
        """How every assignment made before roles were per event keeps working."""
        old_hand = self.person("old@example.com")
        self.give(old_hand, "event-administrator")
        EventUserAssignment.objects.create(event=self.nyc, user=old_hand)
        forget(old_hand)

        self.assertTrue(has_permission(old_hand, "registrations.create", self.nyc))
        self.assertFalse(has_permission(old_hand, "registrations.create", self.winter))

    def test_somebody_with_only_an_event_role_may_sign_in(self):
        organiser = self.person("org@example.com", region=self.masvingo)
        self.assertFalse(Login.has_portal_access(organiser))
        self.put_on(organiser, self.nyc, "ministry-organiser")
        self.assertTrue(Login.has_portal_access(organiser))


class GrantingTests(EventRoleCase):
    def test_an_organiser_cannot_make_somebody_treasurer(self):
        organiser = self.person("org@example.com")
        self.put_on(organiser, self.nyc, "event-administrator")
        treasurer = Role.objects.get(slug="event-treasurer")

        problem = cannot_grant(organiser, treasurer, self.nyc)
        self.assertIn("reports.financial", problem)

    def test_an_organiser_holding_its_rights_can_give_the_gate_role(self):
        organiser = self.person("org@example.com")
        self.put_on(organiser, self.nyc, "event-administrator")
        gate = Role.objects.get(slug="gate")

        self.assertIsNone(cannot_grant(organiser, gate, self.nyc))
        # …but only on their own event.
        self.assertIsNotNone(cannot_grant(organiser, gate, self.winter))

    def test_the_events_team_appoints_the_treasurer(self):
        team = self.person("team@example.com")
        self.give(team, "events-team")
        treasurer = Role.objects.get(slug="event-treasurer")

        self.assertIsNone(cannot_grant(team, treasurer, self.nyc))
        self.assertIsNone(cannot_grant(team, treasurer, self.winter))

    def test_a_system_role_is_never_given_through_an_event(self):
        admin = User.objects.create_superuser(
            email="admin@example.com", password="pw", full_name="Admin"
        )
        treasurer = Role.objects.get(slug="finance-officer")
        self.assertEqual(cannot_grant(admin, treasurer, self.nyc), "That is not an event role.")


class RegionLimitTests(EventRoleCase):
    def test_a_ministry_organiser_is_held_to_their_region(self):
        organiser = self.person("org@example.com", region=self.masvingo)
        self.put_on(organiser, self.nyc, "ministry-organiser")
        self.assertEqual(region_limit(organiser, self.nyc), self.masvingo.pk)

    def test_an_organiser_with_no_region_sees_nobody(self):
        organiser = self.person("org@example.com")
        self.put_on(organiser, self.nyc, "ministry-organiser")
        self.assertEqual(region_limit(organiser, self.nyc), 0)

    def test_the_events_team_is_not_limited(self):
        team = self.person("team@example.com", region=self.gokwe)
        self.give(team, "events-team")
        self.assertIsNone(region_limit(team, self.nyc))

    def test_a_whole_event_organiser_is_not_limited(self):
        organiser = self.person("org@example.com", region=self.gokwe)
        self.put_on(organiser, self.nyc, "event-administrator")
        self.assertIsNone(region_limit(organiser, self.nyc))


class RegionEnforcementTests(EventRoleCase):
    """
    The limit as the endpoints apply it — a Masvingo organiser and two
    households, one from Masvingo and one from Gokwe.
    """

    def setUp(self):
        super().setUp()
        from common.factories import make_attendee, make_contact, make_registration

        self.category = self.nyc.categories.get(name="Adult")
        self.organiser = self.person("org@example.com", region=self.masvingo)
        self.put_on(self.organiser, self.nyc, "ministry-organiser")

        home = make_contact(full_name="Rudo Masvingo", phone="0771111111")
        away = make_contact(full_name="Tapiwa Gokwe", phone="0772222222")
        self.ours = make_registration(
            self.nyc, self.category, make_attendee(home, full_name="Rudo"), region=self.masvingo
        )
        self.theirs = make_registration(
            self.nyc, self.category, make_attendee(away, full_name="Tapiwa"), region=self.gokwe
        )

        _token, plain = AccessToken.objects.issue(self.organiser)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {plain}")

    def url(self, name):
        return reverse(f"events:{name}", kwargs={"event_id": self.nyc.pk})

    def test_the_list_holds_only_their_region(self):
        response = self.client.get(self.url("registration-list"))
        references = [row["reference"] for row in response.data["results"]]
        self.assertEqual(references, [self.ours.reference])

    def test_a_query_parameter_cannot_widen_it(self):
        response = self.client.get(self.url("registration-list"), {"region": self.gokwe.pk})
        self.assertEqual(response.data["count"], 0)

    def test_they_cannot_register_somebody_from_another_region(self):
        body = {
            "contact": {"full_name": "Someone", "phone": "0773333333"},
            "attendees": [
                {"full_name": "Someone", "category": self.category.pk, "region": self.gokwe.pk}
            ],
        }
        response = self.client.post(self.url("registration-list"), body, format="json")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data["code"], "outside_region")

    def test_they_cannot_take_cash_for_another_region(self):
        body = {"references": [self.theirs.reference], "note": ""}
        response = self.client.post(self.url("payment-list"), body, format="json")
        self.assertEqual(response.status_code, 400)

    def test_one_outside_reference_refuses_the_whole_payment(self):
        body = {"references": [self.ours.reference, self.theirs.reference], "note": ""}
        response = self.client.post(self.url("payment-list"), body, format="json")
        self.assertEqual(response.status_code, 400)
        self.ours.refresh_from_db()
        self.assertNotEqual(self.ours.payment_status, "paid")

    def test_they_can_take_cash_for_their_own(self):
        body = {"references": [self.ours.reference], "note": ""}
        response = self.client.post(self.url("payment-list"), body, format="json")
        self.assertEqual(response.status_code, 201, response.data)

    def test_the_dashboard_counts_their_region_only_and_has_no_money(self):
        response = self.client.get(self.url("statistics"))
        self.assertEqual(response.data["headline"]["registered"], 1)
        self.assertIsNone(response.data["headline"]["capacity"])
        self.assertNotIn("finance", response.data)

    def test_the_overview_leaves_out_events_they_see_by_region(self):
        response = self.client.get(reverse("events:overview"))
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("finance", response.data)
        names = str(response.data)
        self.assertNotIn("NYC 2026", names)


class OverviewFinanceTests(EventRoleCase):
    def test_a_treasurer_of_one_event_sees_no_money_across_events(self):
        tinashe = self.person("tinashe@example.com")
        self.put_on(tinashe, self.nyc, "event-treasurer")
        self.put_on(tinashe, self.winter, "gate")
        _token, plain = AccessToken.objects.issue(tinashe)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {plain}")

        response = self.client.get(reverse("events:overview"))
        self.assertNotIn("finance", response.data)


class TeamEndpointTests(EventRoleCase):
    """An event's Team tab, used by the events team."""

    def setUp(self):
        super().setUp()
        self.coordinator = self.person("coord@example.com")
        self.give(self.coordinator, "events-team")
        self.sign_in(self.coordinator)
        self.url = reverse("events:organisers", kwargs={"event_id": self.nyc.pk})

    def sign_in(self, user):
        _token, plain = AccessToken.objects.issue(user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {plain}")

    def test_adding_somebody_with_an_event_role(self):
        newcomer = self.person("new@example.com", region=self.masvingo)
        role = Role.objects.get(slug="ministry-organiser")

        response = self.client.post(self.url, {"user": newcomer.pk, "role": role.pk}, format="json")

        self.assertEqual(response.status_code, 201, response.data)
        entry = next(row for row in response.data if row["id"] == newcomer.pk)
        self.assertEqual(entry["event_role"]["slug"], "ministry-organiser")
        self.assertTrue(has_permission(newcomer, "registrations.create", self.nyc))

    def test_the_events_team_appoints_a_treasurer(self):
        newcomer = self.person("new@example.com")
        role = Role.objects.get(slug="event-treasurer")

        response = self.client.post(self.url, {"user": newcomer.pk, "role": role.pk}, format="json")

        self.assertEqual(response.status_code, 201, response.data)
        self.assertTrue(has_permission(newcomer, "payments.verify", self.nyc))
        self.assertFalse(has_permission(newcomer, "payments.verify", self.winter))

    def test_an_organiser_cannot_change_the_team(self):
        organiser = self.person("org@example.com")
        self.put_on(organiser, self.nyc, "event-administrator")
        self.sign_in(organiser)
        newcomer = self.person("new@example.com")
        role = Role.objects.get(slug="gate")

        response = self.client.post(self.url, {"user": newcomer.pk, "role": role.pk}, format="json")

        self.assertEqual(response.status_code, 403)

    def test_every_event_role_is_offered_and_no_system_role(self):
        url = reverse("events:team-roles", kwargs={"event_id": self.nyc.pk})
        slugs = {row["slug"] for row in self.client.get(url).data}
        self.assertEqual(slugs, {"ministry-organiser", "event-administrator", "event-treasurer", "gate"})

    def test_a_region_limited_role_needs_a_region(self):
        newcomer = self.person("new@example.com")
        role = Role.objects.get(slug="ministry-organiser")

        response = self.client.post(self.url, {"user": newcomer.pk, "role": role.pk}, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("no region", response.data["detail"])
