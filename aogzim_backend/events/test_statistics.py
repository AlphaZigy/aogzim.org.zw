"""
The event dashboard's numbers, and who may see which of them.

The test this file exists for is
`test_an_organiser_without_reports_financial_gets_no_money_at_all`. Section
16.1 asks what happens when an organiser may register but not see finances,
and the answer has to be that the figures never leave the server — not that
React hides them.
"""

import datetime

from django.urls import reverse
from django.utils import timezone

from accounts.models import AccessToken, User
from audit.models import AuditLog
from common.factories import (
    make_attendee,
    make_category,
    make_contact,
    make_registration,
    priced_event,
)
from common.testing import ApiTestCase
from events.models import CustomField, CustomFieldOption, EventUserAssignment
from events.test_api import user_with
from org.models import Assembly, Region
from payments.models import Payment, PaymentItem
from registrations.models import Registration


class StatisticsCase(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.event, self.categories = priced_event(code="NYC26", name="NYC 2026")
        self.event.capacity = 100
        self.event.starts_on = timezone.localdate() + datetime.timedelta(days=90)
        self.event.save(update_fields=["capacity", "starts_on"])

        self.region = Region.objects.create(name="Masvingo")
        self.assembly = Assembly.objects.create(region=self.region, name="Mashava Central")

        self.size = CustomField.objects.create(
            event=self.event, label="T-Shirt Size", kind=CustomField.Kind.DROPDOWN, order=0
        )
        for order, value in enumerate(["S", "M", "L", "XL"]):
            CustomFieldOption.objects.create(field=self.size, value=value, order=order)

        self.url = reverse("events:statistics", kwargs={"event_id": self.event.pk})

    def register(self, name, category="Adult", phone=None, size=None, region=True):
        from registrations.models import RegistrationFieldValue

        contact = make_contact(name, phone or f"07712{abs(hash(name)) % 100000:05d}")
        registration = make_registration(
            self.event,
            self.categories[category],
            make_attendee(contact, name),
            region=self.region if region else None,
            assembly=self.assembly if region else None,
        )
        if size:
            RegistrationFieldValue.objects.create(
                registration=registration,
                field=self.size,
                field_key=self.size.key,
                field_label=self.size.label,
                value=size,
            )
        return registration

    def as_user(self, permissions, **extra):
        person = user_with(permissions, all_events=True, **extra)
        _token, plain = AccessToken.objects.issue(person)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {plain}")
        return person


class HeadlineTests(StatisticsCase):
    def setUp(self):
        super().setUp()
        self.as_user(["events.view", "reports.view", "reports.financial"])

    def test_the_headline_counts(self):
        self.register("Jane Doe")
        self.register("John Doe", "Child")
        cancelled = self.register("Mary Doe", "Child")
        cancelled.cancel("changed their mind")

        headline = self.client.get(self.url).data["headline"]
        self.assertEqual(headline["registered"], 2, "a cancelled registration was counted")
        self.assertEqual(headline["cancelled"], 1)
        self.assertEqual(headline["capacity"], 100)
        self.assertEqual(headline["capacity_used"], 2)

    def test_households_and_attendees_are_different_numbers(self):
        """
        The whole point of section 4.2: three children under one number is
        three attendees and one household.
        """
        contact = make_contact("Jane Doe", "0771234567")
        for name in ["John", "Mary", "Peter"]:
            make_registration(
                self.event, self.categories["Child"], make_attendee(contact, name)
            )

        headline = self.client.get(self.url).data["headline"]
        self.assertEqual(headline["attendees"], 3)
        self.assertEqual(headline["households"], 1)

    def test_days_to_go(self):
        self.assertEqual(self.client.get(self.url).data["headline"]["days_to_go"], 90)


class BreakdownTests(StatisticsCase):
    def setUp(self):
        super().setUp()
        self.as_user(["events.view", "reports.view"])

    def test_by_category(self):
        self.register("Jane Doe", "Adult")
        self.register("John Doe", "Child")
        self.register("Mary Doe", "Child")

        rows = {row["label"]: row["count"] for row in self.client.get(self.url).data["by_category"]}
        self.assertEqual(rows, {"Adult": 1, "Child": 2})

    def test_by_region_names_the_ones_without_a_region(self):
        self.register("Jane Doe")
        self.register("John Doe", region=False)

        rows = {row["label"]: row["count"] for row in self.client.get(self.url).data["by_region"]}
        self.assertEqual(rows, {"Masvingo": 1, "Not given": 1})

    def test_over_time_carries_a_running_total(self):
        self.register("Jane Doe")
        self.register("John Doe")

        series = self.client.get(self.url).data["over_time"]
        self.assertEqual(len(series), 30)
        self.assertEqual(series[-1]["total"], 2)
        self.assertEqual(series[-1]["added"], 2)

    def test_registrations_before_the_window_still_count_in_the_total(self):
        """
        Otherwise a line for an event open six months starts at zero, which
        is a chart that lies.
        """
        old = self.register("Jane Doe")
        Registration.objects.filter(pk=old.pk).update(
            created_at=timezone.now() - datetime.timedelta(days=60)
        )

        series = self.client.get(self.url).data["over_time"]
        self.assertEqual(series[0]["total"], 1)
        self.assertEqual(series[0]["added"], 0)

    def test_both_statuses_are_reported_separately(self):
        self.register("Jane Doe")
        statuses = self.client.get(self.url).data["statuses"]
        self.assertIn("registration", statuses)
        self.assertIn("payment", statuses)
        # Each row carries its own label, because status is never colour alone.
        self.assertTrue(all(row["label"] for row in statuses["payment"]))


class LogisticsTests(StatisticsCase):
    """Section 10.3 — how many shirts, how many beds, how many meals."""

    def setUp(self):
        super().setUp()
        self.as_user(["events.view", "reports.view"])

    def test_it_counts_the_answers(self):
        self.register("Jane Doe", size="M")
        self.register("John Doe", size="M")
        self.register("Mary Doe", size="XL")

        shirts = self.client.get(self.url).data["logistics"]["t-shirt-size"]
        self.assertEqual(shirts["answered"], 3)
        self.assertEqual({row["label"]: row["count"] for row in shirts["rows"]}, {"M": 2, "XL": 1})

    def test_options_keep_the_order_the_administrator_chose(self):
        """
        Sizes run S, M, L, XL. A chart that reorders them commonest-first is
        harder to read, not easier.
        """
        self.register("A", size="XL")
        self.register("B", size="S")
        self.register("C", size="S")

        rows = self.client.get(self.url).data["logistics"]["t-shirt-size"]["rows"]
        self.assertEqual([row["label"] for row in rows], ["S", "XL"])

    def test_free_text_questions_are_left_out(self):
        """Counting free text produces a chart of one-tall bars."""
        CustomField.objects.create(event=self.event, label="Dietary requirements", order=1)
        self.register("Jane Doe", size="M")

        self.assertNotIn("dietary-requirements", self.client.get(self.url).data["logistics"])

    def test_a_cancelled_registration_does_not_need_a_shirt(self):
        cancelled = self.register("Jane Doe", size="M")
        cancelled.cancel()
        self.assertEqual(self.client.get(self.url).data["logistics"], {})


class FinanceGateTests(StatisticsCase):
    """The question section 16.1 asks by name."""

    def setUp(self):
        super().setUp()
        self.registrations = [self.register("Jane Doe"), self.register("John Doe", "Child")]

    def pay(self, registrations):
        payment = Payment.objects.create(
            event=self.event,
            contact=registrations[0].contact,
            amount=sum(r.amount for r in registrations),
            method=Payment.Method.CASH,
        )
        for registration in registrations:
            PaymentItem.objects.create(
                payment=payment, registration=registration, amount=registration.amount
            )
        payment.mark_paid()
        return payment

    def test_an_organiser_without_reports_financial_gets_no_money_at_all(self):
        self.as_user(["events.view", "reports.view", "registrations.view"])
        data = self.client.get(self.url).data

        self.assertIn("headline", data, "they should still see the counts")
        self.assertNotIn(
            "finance", data, "the figures were sent to someone who may not see them"
        )
        self.assertNotIn("collected", str(data))

    def test_a_finance_officer_gets_the_figures(self):
        self.as_user(
            ["events.view", "reports.view", "reports.financial"],
            email="finance@aogzim.org.zw",
            slug="finance",
        )
        self.pay([self.registrations[0]])

        finance = self.client.get(self.url).data["finance"]
        self.assertEqual(finance["expected"], "30.00")
        self.assertEqual(finance["collected"], "20.00")
        self.assertEqual(finance["outstanding"], "10.00")
        self.assertEqual(finance["collected_share"], 67)

    def test_it_breaks_revenue_down_by_method_and_category(self):
        self.as_user(
            ["events.view", "reports.view", "reports.financial"],
            email="finance2@aogzim.org.zw",
            slug="finance2",
        )
        self.pay(self.registrations)

        finance = self.client.get(self.url).data["finance"]
        self.assertEqual([row["label"] for row in finance["by_method"]], ["Cash"])
        self.assertEqual(finance["by_method"][0]["amount"], "30.00")

        adult = next(row for row in finance["by_category"] if row["label"] == "Adult")
        self.assertEqual(adult["collected"], "20.00")

    def test_reports_view_is_needed_at_all(self):
        self.as_user(["events.view"], email="nobody@aogzim.org.zw", slug="nobody")
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_an_unassigned_event_is_refused(self):
        other, _ = priced_event(code="WS26", name="Winter School")
        officer = user_with(
            ["events.view", "reports.view"],
            all_events=False,
            email="officer@aogzim.org.zw",
            slug="officer",
        )
        EventUserAssignment.objects.create(event=self.event, user=officer)
        _token, plain = AccessToken.objects.issue(officer)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {plain}")

        mine = reverse("events:statistics", kwargs={"event_id": self.event.pk})
        theirs = reverse("events:statistics", kwargs={"event_id": other.pk})
        self.assertEqual(self.client.get(mine).status_code, 200)
        self.assertEqual(self.client.get(theirs).status_code, 403)


class OrganiserAssignmentTests(StatisticsCase):
    def setUp(self):
        super().setUp()
        self.admin = self.as_user(["events.view", "events.update"])
        self.url = reverse("events:organisers", kwargs={"event_id": self.event.pk})

        self.officer = user_with(
            ["events.view", "registrations.create"],
            all_events=False,
            email="officer@aogzim.org.zw",
            slug="officer",
        )

    def test_assigning_an_organiser(self):
        response = self.client.post(self.url, {"user": self.officer.pk}, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual([row["email"] for row in response.data], [self.officer.email])

    def test_it_grants_them_access_at_once(self):
        from accounts.access import has_permission

        self.assertFalse(has_permission(self.officer, "registrations.create", self.event))
        self.client.post(self.url, {"user": self.officer.pk}, format="json")
        self.assertTrue(has_permission(self.officer, "registrations.create", self.event))

    def test_removing_them_revokes_it_at_once(self):
        from accounts.access import has_permission

        self.client.post(self.url, {"user": self.officer.pk}, format="json")
        self.client.delete(f"{self.url}?user={self.officer.pk}")
        self.assertFalse(has_permission(self.officer, "registrations.create", self.event))

    def test_assigning_twice_is_harmless(self):
        self.client.post(self.url, {"user": self.officer.pk}, format="json")
        response = self.client.post(self.url, {"user": self.officer.pk}, format="json")
        self.assertEqual(len(response.data), 1)

    def test_somebody_with_no_role_cannot_be_assigned(self):
        """
        An assignment on its own grants nothing, and reads as a system that
        did not work rather than a step that was missed.
        """
        nobody = User.objects.create_user(
            email="nobody@aogzim.org.zw", password="pw", full_name="Nobody"
        )
        response = self.client.post(self.url, {"user": nobody.pk}, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("holds no role", response.data["detail"])

    def test_a_disabled_account_cannot_be_assigned(self):
        self.officer.is_active = False
        self.officer.save(update_fields=["is_active"])

        response = self.client.post(self.url, {"user": self.officer.pk}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("disabled", response.data["detail"])

    def test_viewing_does_not_imply_assigning(self):
        viewer = user_with(
            ["events.view"], all_events=True, email="viewer@aogzim.org.zw", slug="viewer"
        )
        _token, plain = AccessToken.objects.issue(viewer)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {plain}")

        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.assertEqual(
            self.client.post(self.url, {"user": self.officer.pk}, format="json").status_code, 403
        )

    def test_it_is_audited(self):
        self.client.post(self.url, {"user": self.officer.pk}, format="json")
        entry = AuditLog.objects.filter(action="events.update").first()
        self.assertIn("assigned", entry.summary)
        self.assertIn("NYC 2026", entry.summary)
