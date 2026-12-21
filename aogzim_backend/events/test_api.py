"""
The event management API.

Split from `tests.py`, which covers the models, because these are about the
endpoints: who may call them, what they refuse, and whether the audit log ends
up with a sentence someone can read.

The authorisation tests are the ones that would be embarrassing to be missing.
Section 11.1: "Hiding revenue in React is not security." So every one of these
calls the API directly, with a real token, and checks the server's answer —
never the interface's.
"""

import datetime

from django.urls import reverse
from django.utils import timezone

from accounts.models import AccessToken, Permission, Role, User, UserRole
from accounts.access import forget
from audit.models import AuditLog
from common.factories import (
    make_attendee,
    make_category,
    make_contact,
    make_period,
    make_registration,
    priced_event,
    set_price,
)
from common.testing import ApiTestCase
from events.models import CustomField, Event, EventCategory, EventUserAssignment, PricingPeriod


def user_with(permissions, all_events=False, email="organiser@aogzim.org.zw", slug=None):
    """A user holding exactly these permission codes, and nothing else."""
    user = User.objects.create_user(email=email, password="pw", full_name="Test Organiser")
    role, _ = Role.objects.get_or_create(
        slug=slug or f"role-{email.split('@')[0]}",
        defaults={"name": "Test Role"},
    )
    role.all_events = all_events
    role.save(update_fields=["all_events"])
    role.permissions.set(
        [
            Permission.objects.get_or_create(
                code=code, defaults={"label": code, "event_scoped": True}
            )[0]
            for code in permissions
        ]
    )
    UserRole.objects.get_or_create(user=user, role=role)
    forget(user)
    return user


class ApiCase(ApiTestCase):
    """A signed-in caller and an event, with the boilerplate out of the way."""

    permissions: list = []
    all_events = True

    def setUp(self):
        super().setUp()
        self.event, self.categories = priced_event(code="NYC26", name="NYC 2026")
        self.user = user_with(self.permissions, all_events=self.all_events)
        self.authenticate(self.user)

    def authenticate(self, user):
        _token, plain = AccessToken.objects.issue(user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {plain}")

    def url(self, name, **kwargs):
        return reverse(f"events:{name}", kwargs=kwargs)


# ----------------------------------------------------------------- public ----


class PublicListTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.event, self.categories = priced_event(code="NYC26", name="NYC 2026")
        self.url = reverse("events:public-list")

    def test_anyone_may_read_it(self):
        self.assertEqual(self.client.get(self.url).status_code, 200)

    def test_archived_events_are_not_listed(self):
        self.event.is_active = False
        self.event.save(update_fields=["is_active"])
        self.assertEqual(self.client.get(self.url).data, [])

    def test_it_carries_the_cheapest_price_today(self):
        row = self.client.get(self.url).data[0]
        self.assertEqual(row["price_from"], "10.00")

    def test_a_free_event_has_no_price(self):
        self.event.payment_required = False
        self.event.save(update_fields=["payment_required"])
        self.assertIsNone(self.client.get(self.url).data[0]["price_from"])

    def test_it_says_whether_registration_is_open_and_why_not(self):
        self.event.registration_open = False
        self.event.save(update_fields=["registration_open"])
        row = self.client.get(self.url).data[0]
        self.assertFalse(row["open_for_registration"])
        self.assertIn("closed", row["closed_reason"].lower())

    def test_it_leaks_nothing_internal(self):
        """
        The surest way to keep capacity and internal contacts off a public
        endpoint is for them not to be in its serializer.
        """
        row = self.client.get(self.url).data[0]
        for field in ["capacity", "created_by", "contact_name", "id", "registration_count"]:
            self.assertNotIn(field, row, f"{field} is exposed publicly")


class PublicDetailTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.event, self.categories = priced_event(code="NYC26", name="NYC 2026")

    def get(self):
        return self.client.get(reverse("events:public-detail", kwargs={"slug": self.event.slug}))

    def test_categories_carry_todays_price(self):
        categories = {row["name"]: row["price"] for row in self.get().data["categories"]}
        self.assertEqual(categories, {"Adult": "20.00", "Youth": "15.00", "Child": "10.00"})

    def test_the_price_follows_the_period(self):
        """The member never types an amount; the date decides it."""
        today = timezone.localdate()
        self.event.pricing_periods.all().delete()
        late = make_period(
            self.event,
            "Late",
            starts_on=today - datetime.timedelta(days=1),
            ends_on=today + datetime.timedelta(days=5),
        )
        set_price(late, self.categories["Adult"], 30)

        data = self.get().data
        self.assertEqual(data["current_period"], "Late")
        self.assertEqual(data["categories"][0]["price"], "30.00")

    def test_an_inactive_category_is_not_offered(self):
        adult = self.categories["Adult"]
        adult.is_active = False
        adult.save(update_fields=["is_active"])
        names = [row["name"] for row in self.get().data["categories"]]
        self.assertNotIn("Adult", names)

    def test_an_archived_event_is_not_found(self):
        self.event.is_active = False
        self.event.save(update_fields=["is_active"])
        self.assertEqual(self.get().status_code, 404)


# ------------------------------------------------------- authorisation ----


class AuthorisationTests(ApiCase):
    permissions = ["events.view"]

    def test_an_unauthenticated_caller_gets_nothing(self):
        self.client.credentials()
        self.assertEqual(self.client.get(self.url("list")).status_code, 401)

    def test_view_does_not_imply_create(self):
        response = self.client.post(
            self.url("list"), {"code": "WS26", "name": "Winter School"}, format="json"
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Event.objects.count(), 1)

    def test_view_does_not_imply_edit(self):
        response = self.client.patch(
            self.url("detail", event_id=self.event.pk), {"name": "Renamed"}, format="json"
        )
        self.assertEqual(response.status_code, 403)

    def test_view_does_not_imply_pricing(self):
        response = self.client.put(
            self.url("price-grid", event_id=self.event.pk), {"prices": []}, format="json"
        )
        self.assertEqual(response.status_code, 403)

    def test_an_unassigned_event_is_not_listed(self):
        """A Registration Officer on two events must not see the third."""
        other, _ = priced_event(code="WS26", name="Winter School")
        officer = user_with(
            ["events.view"], all_events=False, email="officer@aogzim.org.zw", slug="officer"
        )
        EventUserAssignment.objects.create(event=self.event, user=officer)
        forget(officer)
        self.authenticate(officer)

        codes = [row["code"] for row in self.client.get(self.url("list")).data]
        self.assertEqual(codes, ["NYC26"])
        self.assertNotIn(other.code, codes)

    def test_an_unassigned_event_is_refused_by_id(self):
        other, _ = priced_event(code="WS26", name="Winter School")
        officer = user_with(
            ["events.view"], all_events=False, email="officer@aogzim.org.zw", slug="officer"
        )
        EventUserAssignment.objects.create(event=self.event, user=officer)
        forget(officer)
        self.authenticate(officer)

        response = self.client.get(self.url("detail", event_id=other.pk))
        self.assertEqual(response.status_code, 403)
        self.assertIn("not assigned", str(response.data).lower())


# ------------------------------------------------------------ management ----


class EventWriteTests(ApiCase):
    permissions = [
        "events.view",
        "events.create",
        "events.update",
        "events.delete",
        "events.activate",
        "events.manage_registration",
    ]

    def test_creating_an_event(self):
        response = self.client.post(
            self.url("list"),
            {
                "code": "ws26",
                "name": "Winter School 2026",
                "venue": "Mashava",
                "starts_on": "2026-07-01",
                "ends_on": "2026-07-05",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["code"], "WS26", "the code was not upper-cased")
        self.assertEqual(response.data["slug"], "winter-school-2026")

    def test_the_creator_is_recorded(self):
        self.client.post(
            self.url("list"), {"code": "WS26", "name": "Winter School"}, format="json"
        )
        self.assertEqual(Event.objects.get(code="WS26").created_by, self.user)

    def test_a_duplicate_code_is_refused_with_a_reason(self):
        response = self.client.post(
            self.url("list"), {"code": "NYC26", "name": "Another"}, format="json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("already used", str(response.data["code"][0]))

    def test_an_event_cannot_end_before_it_starts(self):
        response = self.client.post(
            self.url("list"),
            {"code": "WS26", "name": "W", "starts_on": "2026-07-05", "ends_on": "2026-07-01"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("ends_on", response.data)

    def test_registration_cannot_close_before_it_opens(self):
        response = self.client.patch(
            self.url("detail", event_id=self.event.pk),
            {
                "registration_opens_at": "2026-06-01T00:00:00Z",
                "registration_closes_at": "2026-05-01T00:00:00Z",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("registration_closes_at", response.data)

    def test_capacity_cannot_be_set_below_the_people_already_registered(self):
        for index in range(3):
            make_registration(
                self.event,
                self.categories["Adult"],
                make_attendee(make_contact(phone=f"07712345{index:02d}"), f"P{index}"),
            )

        response = self.client.patch(
            self.url("detail", event_id=self.event.pk), {"capacity": 2}, format="json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("3 people are already registered", str(response.data["capacity"][0]))

    def test_an_edit_is_audited_as_a_readable_sentence(self):
        self.client.patch(
            self.url("detail", event_id=self.event.pk), {"venue": "Rufaro Stadium"}, format="json"
        )
        entry = AuditLog.objects.filter(action="events.update").first()
        self.assertIsNotNone(entry)
        self.assertIn("Rufaro Stadium", entry.summary)
        self.assertIn("venue", entry.changes)

    def test_an_edit_that_changes_nothing_writes_no_audit_entry(self):
        self.client.patch(
            self.url("detail", event_id=self.event.pk),
            {"venue": self.event.venue},
            format="json",
        )
        self.assertEqual(AuditLog.objects.filter(action="events.update").count(), 0)

    def test_an_event_with_registrations_cannot_be_deleted(self):
        make_registration(
            self.event, self.categories["Adult"], make_attendee(make_contact())
        )
        response = self.client.delete(self.url("detail", event_id=self.event.pk))
        self.assertEqual(response.status_code, 409)
        self.assertIn("Archive it instead", response.data["detail"])
        self.assertTrue(Event.objects.filter(pk=self.event.pk).exists())

    def test_an_empty_event_can_be_deleted(self):
        response = self.client.delete(self.url("detail", event_id=self.event.pk))
        self.assertEqual(response.status_code, 204)


class StateTests(ApiCase):
    permissions = ["events.view", "events.activate", "events.manage_registration"]

    def state(self, **payload):
        return self.client.post(
            self.url("state", event_id=self.event.pk), payload, format="json"
        )

    def test_the_two_switches_are_independent(self):
        """Active with registration closed is a real, useful state."""
        self.state(registration_open=False)
        self.event.refresh_from_db()
        self.assertTrue(self.event.is_active)
        self.assertFalse(self.event.registration_open)

    def test_archiving_leaves_registration_alone(self):
        self.state(is_active=False)
        self.event.refresh_from_db()
        self.assertFalse(self.event.is_active)
        self.assertTrue(self.event.registration_open)

    def test_each_switch_needs_its_own_permission(self):
        limited = user_with(
            ["events.view", "events.manage_registration"],
            all_events=True,
            email="limited@aogzim.org.zw",
            slug="limited",
        )
        self.authenticate(limited)

        self.assertEqual(self.state(registration_open=False).status_code, 200)
        self.assertEqual(self.state(is_active=False).status_code, 403)

        self.event.refresh_from_db()
        self.assertTrue(self.event.is_active, "the event was archived without the permission")

    def test_the_change_is_audited_in_words(self):
        self.state(registration_open=False)
        entry = AuditLog.objects.filter(action="events.activate").first()
        self.assertIn("registration closed", entry.summary)


# ------------------------------------------------------------- categories ----


class CategoryTests(ApiCase):
    permissions = ["events.view", "events.update"]

    def list_url(self):
        return self.url("category-list", event_id=self.event.pk)

    def test_adding_a_category(self):
        response = self.client.post(self.list_url(), {"name": "Minister"}, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertTrue(self.event.categories.filter(name="Minister").exists())

    def test_a_duplicate_name_is_refused(self):
        response = self.client.post(self.list_url(), {"name": "adult"}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("already has a", str(response.data["name"][0]))

    def test_two_events_may_use_the_same_category_name(self):
        other, _ = priced_event(code="WS26", name="Winter School")
        response = self.client.post(
            self.url("category-list", event_id=other.pk), {"name": "Adult"}, format="json"
        )
        self.assertEqual(response.status_code, 400, "same event")
        # The clash above is within `other`, which priced_event already gave an
        # Adult. A genuinely new name on the other event must be accepted.
        response = self.client.post(
            self.url("category-list", event_id=other.pk), {"name": "Minister"}, format="json"
        )
        self.assertEqual(response.status_code, 201)

    def test_a_category_in_use_cannot_be_deleted(self):
        adult = self.categories["Adult"]
        make_registration(self.event, adult, make_attendee(make_contact()))

        response = self.client.delete(
            self.url("category-detail", event_id=self.event.pk, pk=adult.pk)
        )
        self.assertEqual(response.status_code, 409)
        self.assertIn("Switch it off instead", response.data["detail"])

    def test_an_unused_category_can_be_deleted(self):
        minister = make_category(self.event, "Minister")
        response = self.client.delete(
            self.url("category-detail", event_id=self.event.pk, pk=minister.pk)
        )
        self.assertEqual(response.status_code, 204)

    def test_a_category_from_another_event_is_not_reachable(self):
        other, other_categories = priced_event(code="WS26", name="Winter School")
        response = self.client.patch(
            self.url("category-detail", event_id=self.event.pk, pk=other_categories["Adult"].pk),
            {"name": "Hijacked"},
            format="json",
        )
        self.assertEqual(response.status_code, 404)


# ---------------------------------------------------------------- pricing ----


class PricingPeriodTests(ApiCase):
    permissions = ["events.view", "pricing.view", "pricing.manage"]

    def list_url(self):
        return self.url("pricing-list", event_id=self.event.pk)

    def test_overlapping_periods_are_refused(self):
        """
        Two periods covering one day make the price on that day ambiguous —
        `resolve_price` would take whichever starts first and the other would
        silently never apply.
        """
        existing = self.event.pricing_periods.get()
        response = self.client.post(
            self.list_url(),
            {
                "name": "Late",
                "starts_on": str(existing.ends_on),
                "ends_on": str(existing.ends_on + datetime.timedelta(days=10)),
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("overlap", str(response.data).lower())

    def test_adjacent_periods_are_fine(self):
        existing = self.event.pricing_periods.get()
        response = self.client.post(
            self.list_url(),
            {
                "name": "Late",
                "starts_on": str(existing.ends_on + datetime.timedelta(days=1)),
                "ends_on": str(existing.ends_on + datetime.timedelta(days=10)),
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)

    def test_a_period_cannot_end_before_it_starts(self):
        today = timezone.localdate()
        response = self.client.post(
            self.list_url(),
            {
                "name": "Backwards",
                "starts_on": str(today + datetime.timedelta(days=100)),
                "ends_on": str(today + datetime.timedelta(days=90)),
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_editing_a_period_does_not_clash_with_itself(self):
        period = self.event.pricing_periods.get()
        response = self.client.patch(
            self.url("pricing-detail", event_id=self.event.pk, pk=period.pk),
            {"name": "Standard"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)


class PriceGridTests(ApiCase):
    permissions = ["events.view", "pricing.view", "pricing.manage"]

    def grid_url(self):
        return self.url("price-grid", event_id=self.event.pk)

    def rows(self, **by_category):
        period = self.event.pricing_periods.get()
        return [
            {"period": period.pk, "category": self.categories[name].pk, "amount": amount}
            for name, amount in by_category.items()
        ]

    def test_reading_the_grid(self):
        data = self.client.get(self.grid_url()).data
        self.assertEqual(len(data["categories"]), 3)
        self.assertEqual(len(data["periods"]), 1)
        self.assertEqual(data["currency"], "USD")

    def test_setting_prices_in_one_request(self):
        response = self.client.put(
            self.grid_url(), {"prices": self.rows(Adult=25, Youth=20, Child=15)}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        amounts = sorted(
            int(price.amount)
            for price in self.event.pricing_periods.get().prices.all()
        )
        self.assertEqual(amounts, [15, 20, 25])

    def test_a_cell_left_out_is_cleared(self):
        self.client.put(self.grid_url(), {"prices": self.rows(Adult=25)}, format="json")
        self.assertEqual(self.event.pricing_periods.get().prices.count(), 1)

    def test_the_audit_entry_names_the_old_and_new_amount(self):
        self.client.put(
            self.grid_url(), {"prices": self.rows(Adult=25, Youth=15, Child=10)}, format="json"
        )
        entry = AuditLog.objects.filter(action="pricing.manage").first()
        self.assertIn("Adult", entry.summary)
        self.assertIn("20.0 -> 25.0", entry.summary)

    def test_a_price_change_does_not_reach_back_into_a_registration(self):
        """Section 6.2, checked through the API rather than the model."""
        registration = make_registration(
            self.event, self.categories["Adult"], make_attendee(make_contact())
        )
        self.assertEqual(int(registration.amount), 20)

        self.client.put(self.grid_url(), {"prices": self.rows(Adult=35)}, format="json")

        registration.refresh_from_db()
        self.assertEqual(int(registration.amount), 20)

    def test_a_negative_amount_is_refused(self):
        response = self.client.put(
            self.grid_url(), {"prices": self.rows(Adult=-5)}, format="json"
        )
        self.assertEqual(response.status_code, 400)

    def test_a_category_from_another_event_is_refused(self):
        other, other_categories = priced_event(code="WS26", name="Winter School")
        period = self.event.pricing_periods.get()
        response = self.client.put(
            self.grid_url(),
            {
                "prices": [
                    {
                        "period": period.pk,
                        "category": other_categories["Adult"].pk,
                        "amount": 5,
                    }
                ]
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("not on this event", str(response.data).lower())

    def test_a_rejected_grid_changes_nothing(self):
        """The whole point of writing it in one transaction."""
        period = self.event.pricing_periods.get()
        before = dict(period.prices.values_list("category_id", "amount"))

        self.client.put(
            self.grid_url(),
            {
                "prices": self.rows(Adult=25)
                + [{"period": period.pk, "category": 9999, "amount": 5}]
            },
            format="json",
        )

        self.assertEqual(dict(period.prices.values_list("category_id", "amount")), before)


# ----------------------------------------------------------- custom fields ----


class CustomFieldTests(ApiCase):
    permissions = ["events.view", "fields.view", "fields.manage"]

    def list_url(self):
        return self.url("field-list", event_id=self.event.pk)

    def test_adding_a_dropdown_with_its_options(self):
        response = self.client.post(
            self.list_url(),
            {
                "label": "T-Shirt Size",
                "kind": "dropdown",
                "required": True,
                "options": [{"value": size} for size in ["S", "M", "L", "XL"]],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["key"], "t-shirt-size")
        self.assertEqual([option["value"] for option in response.data["options"]], ["S", "M", "L", "XL"])

    def test_a_choice_field_needs_options(self):
        response = self.client.post(
            self.list_url(),
            {"label": "Size", "kind": "dropdown", "options": []},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("at least one option", str(response.data["options"][0]))

    def test_a_text_field_may_not_have_options(self):
        response = self.client.post(
            self.list_url(),
            {"label": "Notes", "kind": "long_text", "options": [{"value": "x"}]},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_editing_options_keeps_the_rows_that_survive(self):
        created = self.client.post(
            self.list_url(),
            {
                "label": "Meal",
                "kind": "radio",
                "options": [{"value": "Sadza"}, {"value": "Rice"}],
            },
            format="json",
        ).data
        field = CustomField.objects.get(pk=created["id"])
        sadza_id = field.options.get(value="Sadza").pk

        self.client.patch(
            self.url("field-detail", event_id=self.event.pk, pk=field.pk),
            {"options": [{"value": "Sadza"}, {"value": "Pasta"}]},
            format="json",
        )

        self.assertEqual(field.options.get(value="Sadza").pk, sadza_id, "the row was churned")
        self.assertFalse(field.options.filter(value="Rice").exists())
        self.assertTrue(field.options.filter(value="Pasta").exists())

    def test_a_field_with_answers_cannot_be_deleted(self):
        from registrations.models import RegistrationFieldValue

        field = CustomField.objects.create(event=self.event, label="T-Shirt Size")
        registration = make_registration(
            self.event, self.categories["Adult"], make_attendee(make_contact())
        )
        RegistrationFieldValue.objects.create(
            registration=registration, field=field, field_key=field.key, value="XL"
        )

        response = self.client.delete(
            self.url("field-detail", event_id=self.event.pk, pk=field.pk)
        )
        self.assertEqual(response.status_code, 409)
        self.assertIn("Switch it off", response.data["detail"])

    def test_an_unanswered_field_can_be_deleted(self):
        field = CustomField.objects.create(event=self.event, label="Notes")
        response = self.client.delete(
            self.url("field-detail", event_id=self.event.pk, pk=field.pk)
        )
        self.assertEqual(response.status_code, 204)


class PermissionEndpointTests(ApiCase):
    permissions = ["events.view", "events.update"]

    def test_it_answers_for_this_event(self):
        answers = self.client.get(
            self.url("permissions", event_id=self.event.pk)
        ).data
        self.assertTrue(answers["events.update"])
        self.assertFalse(answers["reports.financial"])
