"""
The registration flow.

The tests that matter most here are the ones section 8 is built around: a
parent registering three children in one submission, the price locked per
attendee from the day they registered, a duplicate warned about rather than
refused, and one phone number returning every attendee behind it.
"""

import datetime

from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import AccessToken
from audit.models import AuditLog
from common.factories import make_period, priced_event, set_price
from common.testing import ApiTestCase
from events.models import CustomField, CustomFieldOption, EventUserAssignment
from events.test_api import user_with
from org.models import Assembly, Region
from registrations.models import Attendee, Contact, Registration


class RegisterCase(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.event, self.categories = priced_event(code="NYC26", name="NYC 2026")
        self.url = reverse("events:public-register", kwargs={"slug": self.event.slug})

        self.region = Region.objects.create(name="Masvingo")
        self.assembly = Assembly.objects.create(region=self.region, name="Mashava Central")

    def payload(self, attendees=None, **extra):
        body = {
            "contact": {"full_name": "Jane Doe", "phone": "0771234567", "email": "jane@example.com"},
            "attendees": attendees
            or [{"full_name": "Jane Doe", "category": self.categories["Adult"].pk}],
        }
        body.update(extra)
        return body

    def post(self, body=None):
        return self.client.post(self.url, body or self.payload(), format="json")


class SelfRegistrationTests(RegisterCase):
    def test_a_member_registers_without_an_account(self):
        response = self.post()
        self.assertEqual(response.status_code, 201)
        self.assertEqual(len(response.data["registrations"]), 1)
        self.assertTrue(response.data["registrations"][0]["reference"].startswith("NYC26-"))

    def test_the_confirmation_carries_what_section_8_5_asks_for(self):
        row = self.post().data["registrations"][0]
        for field in [
            "reference",
            "attendee_name",
            "event_name",
            "category_name",
            "status",
            "payment_status",
            "amount",
            "created_at",
            "contact_name",
        ]:
            self.assertIn(field, row, field)

    def test_the_price_is_resolved_not_submitted(self):
        """Section 6 — the member never types an amount."""
        response = self.post(
            self.payload(
                attendees=[
                    {
                        "full_name": "Jane Doe",
                        "category": self.categories["Adult"].pk,
                        "amount": 1,  # ignored: not a field the serializer accepts
                    }
                ]
            )
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["registrations"][0]["amount"], "20.00")

    def test_region_and_assembly_are_recorded(self):
        response = self.post(
            self.payload(
                attendees=[
                    {
                        "full_name": "Jane Doe",
                        "category": self.categories["Adult"].pk,
                        "region": self.region.pk,
                        "assembly": self.assembly.pk,
                    }
                ]
            )
        )
        self.assertEqual(response.data["registrations"][0]["assembly_name"], "Mashava Central")

    def test_an_assembly_implies_its_region(self):
        """So a form that only asked for the assembly still reports regionally."""
        self.post(
            self.payload(
                attendees=[
                    {
                        "full_name": "Jane Doe",
                        "category": self.categories["Adult"].pk,
                        "assembly": self.assembly.pk,
                    }
                ]
            )
        )
        self.assertEqual(Registration.objects.get().region, self.region)

    def test_an_assembly_from_another_region_is_refused(self):
        other = Region.objects.create(name="Harare")
        response = self.post(
            self.payload(
                attendees=[
                    {
                        "full_name": "Jane Doe",
                        "category": self.categories["Adult"].pk,
                        "region": other.pk,
                        "assembly": self.assembly.pk,
                    }
                ]
            )
        )
        self.assertEqual(response.status_code, 400)

    def test_a_category_from_another_event_is_refused(self):
        other, other_categories = priced_event(code="WS26", name="Winter School")
        response = self.post(
            self.payload(
                attendees=[
                    {"full_name": "Jane Doe", "category": other_categories["Adult"].pk}
                ]
            )
        )
        self.assertEqual(response.status_code, 400)

    def test_the_honeypot_rejects_a_script(self):
        response = self.post(self.payload(website="https://example.com"))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Registration.objects.count(), 0)

    def test_the_caller_is_recorded_for_triage(self):
        self.post()
        registration = Registration.objects.get()
        self.assertTrue(registration.submitted_ip)

    def test_registering_is_audited(self):
        self.post()
        entry = AuditLog.objects.filter(action="registrations.create").first()
        self.assertIn("Jane Doe", entry.summary)
        self.assertIn("NYC 2026", entry.summary)


class FamilyTests(RegisterCase):
    """Section 8.2 — one contact, several attendees, one submission."""

    def family(self):
        return self.payload(
            attendees=[
                {"full_name": "Jane Doe", "category": self.categories["Adult"].pk},
                {"full_name": "John Doe", "category": self.categories["Child"].pk},
                {"full_name": "Mary Doe", "category": self.categories["Child"].pk},
            ]
        )

    def test_one_phone_number_registers_three_people(self):
        response = self.post(self.family())
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Contact.objects.count(), 1)
        self.assertEqual(Attendee.objects.count(), 3)
        self.assertEqual(Registration.objects.count(), 3)

    def test_the_total_is_the_specifications_worked_example(self):
        """$20 + $10 + $10 = $40."""
        response = self.post(self.family())
        self.assertEqual(response.data["total"], "40.00")

    def test_each_attendee_keeps_their_own_price(self):
        response = self.post(self.family())
        amounts = sorted(row["amount"] for row in response.data["registrations"])
        self.assertEqual(amounts, ["10.00", "10.00", "20.00"])

    def test_one_bad_attendee_registers_nobody(self):
        """
        Two children registered and the third lost to a validation error is
        worse than an error, because nobody can tell which happened.
        """
        body = self.family()
        body["attendees"][2]["category"] = 999999
        response = self.post(body)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Registration.objects.count(), 0)
        self.assertEqual(Contact.objects.count(), 0)

    def test_a_returning_contact_is_not_duplicated(self):
        self.post()
        other, other_categories = priced_event(code="WS26", name="Winter School")
        self.client.post(
            reverse("events:public-register", kwargs={"slug": other.slug}),
            {
                "contact": {"full_name": "Jane Doe", "phone": "+263 77 123 4567"},
                "attendees": [
                    {"full_name": "Jane Doe", "category": other_categories["Adult"].pk}
                ],
            },
            format="json",
        )
        self.assertEqual(Contact.objects.count(), 1, "the same number became two contacts")

    def test_twenty_at_a_time_is_the_limit(self):
        body = self.payload(
            attendees=[
                {"full_name": f"Person {index}", "category": self.categories["Adult"].pk}
                for index in range(21)
            ]
        )
        self.assertEqual(self.post(body).status_code, 400)


class DuplicateTests(RegisterCase):
    """Section 8.4 — warn, do not refuse."""

    def test_a_repeat_is_warned_about(self):
        self.post()
        response = self.post()

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["code"], "duplicate")
        self.assertEqual(len(response.data["duplicates"]), 1)
        self.assertEqual(Registration.objects.count(), 1, "the second one was written anyway")

    def test_the_warning_names_the_existing_registration(self):
        first = self.post().data["registrations"][0]["reference"]
        warning = self.post().data["duplicates"][0]
        self.assertEqual(warning["reference"], first)
        self.assertEqual(warning["name"], "Jane Doe")

    def test_acknowledging_it_goes_through(self):
        self.post()
        response = self.post(self.payload(acknowledge_duplicates=True))
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Registration.objects.count(), 2)

    def test_a_different_person_on_the_same_number_is_not_a_duplicate(self):
        self.post()
        response = self.post(
            self.payload(
                attendees=[{"full_name": "John Doe", "category": self.categories["Child"].pk}]
            )
        )
        self.assertEqual(response.status_code, 201)


class ClosedEventTests(RegisterCase):
    def test_a_closed_event_refuses_with_the_reason(self):
        self.event.registration_open = False
        self.event.save(update_fields=["registration_open"])

        response = self.post()
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["code"], "closed")
        self.assertIn("closed", response.data["detail"].lower())

    def test_an_archived_event_is_not_found(self):
        self.event.is_active = False
        self.event.save(update_fields=["is_active"])
        self.assertEqual(self.post().status_code, 404)

    def test_registering_outside_the_window_is_refused(self):
        self.event.registration_closes_at = timezone.now() - datetime.timedelta(days=1)
        self.event.save(update_fields=["registration_closes_at"])
        self.assertEqual(self.post().status_code, 409)

    def test_a_full_event_refuses(self):
        self.event.capacity = 1
        self.event.save(update_fields=["capacity"])
        self.post()

        response = self.post(
            self.payload(
                attendees=[{"full_name": "John Doe", "category": self.categories["Child"].pk}]
            )
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["code"], "capacity")

    def test_a_family_larger_than_the_remaining_places_is_refused_before_writing(self):
        self.event.capacity = 2
        self.event.save(update_fields=["capacity"])

        response = self.post(
            self.payload(
                attendees=[
                    {"full_name": f"Person {index}", "category": self.categories["Adult"].pk}
                    for index in range(3)
                ]
            )
        )
        self.assertEqual(response.status_code, 409)
        self.assertIn("2 place", response.data["detail"])
        self.assertEqual(Registration.objects.count(), 0)

    def test_a_paid_event_with_no_price_today_refuses_rather_than_charging_nothing(self):
        self.event.pricing_periods.all().delete()
        response = self.post()

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["code"], "no_price")
        self.assertEqual(Registration.objects.count(), 0)


class OnlinePaymentAvailabilityTests(RegisterCase):
    """
    Whether to offer paying online is two questions, not one.

    A "Pay now" button that always answers "payment is not set up" is worse
    than no button — it is the point at which someone stops trusting the rest
    of the page.
    """

    def detail(self):
        return self.client.get(
            reverse("events:public-detail", kwargs={"slug": self.event.slug})
        ).data

    def test_an_unconfigured_gateway_means_no_online_payment(self):
        self.assertTrue(self.detail()["payment_required"])
        self.assertFalse(self.detail()["online_payment_available"])

    @override_settings(PAYNOW_INTEGRATION_ID="1234", PAYNOW_INTEGRATION_KEY="a-key")
    def test_a_configured_gateway_on_a_paid_event_offers_it(self):
        self.assertTrue(self.detail()["online_payment_available"])

    @override_settings(PAYNOW_INTEGRATION_ID="1234", PAYNOW_INTEGRATION_KEY="a-key")
    def test_a_free_event_never_offers_it(self):
        self.event.payment_required = False
        self.event.save(update_fields=["payment_required"])
        self.assertFalse(self.detail()["online_payment_available"])


class FreeEventTests(ApiTestCase):
    def test_a_free_event_confirms_immediately(self):
        """Section 5.4 — register, then confirmation. No gateway."""
        event, categories = priced_event(code="FREE26", name="Free Event")
        event.payment_required = False
        event.save(update_fields=["payment_required"])

        response = self.client.post(
            reverse("events:public-register", kwargs={"slug": event.slug}),
            {
                "contact": {"full_name": "Jane Doe", "phone": "0771234567"},
                "attendees": [{"full_name": "Jane Doe", "category": categories["Adult"].pk}],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        row = response.data["registrations"][0]
        self.assertEqual(row["status"], "confirmed")
        self.assertEqual(row["payment_status"], "not_required")
        self.assertEqual(row["amount"], "0.00")
        self.assertFalse(response.data["payment_required"])


class DynamicFieldTests(RegisterCase):
    """Section 7 — the form is composed from what the administrator configured."""

    def setUp(self):
        super().setUp()
        self.size = CustomField.objects.create(
            event=self.event,
            label="T-Shirt Size",
            kind=CustomField.Kind.DROPDOWN,
            required=True,
            order=0,
        )
        for order, value in enumerate(["S", "M", "L", "XL"]):
            CustomFieldOption.objects.create(field=self.size, value=value, order=order)

        self.diet = CustomField.objects.create(
            event=self.event, label="Dietary requirements", order=1
        )
        self.accommodation = CustomField.objects.create(
            event=self.event,
            label="Do you need accommodation?",
            kind=CustomField.Kind.YES_NO,
            required=True,
            order=2,
        )

    def attendee(self, **answers):
        return {
            "full_name": "Jane Doe",
            "category": self.categories["Adult"].pk,
            "answers": answers,
        }

    def test_the_form_config_is_published_with_the_event(self):
        response = self.client.get(
            reverse("events:public-detail", kwargs={"slug": self.event.slug})
        )
        keys = [field["key"] for field in response.data["custom_fields"]]
        self.assertEqual(keys, ["t-shirt-size", "dietary-requirements", "do-you-need-accommodation"])
        self.assertEqual(
            [option["value"] for option in response.data["custom_fields"][0]["options"]],
            ["S", "M", "L", "XL"],
        )

    def test_answers_are_stored_against_the_registration(self):
        response = self.post(
            self.payload(
                attendees=[
                    self.attendee(
                        **{
                            "t-shirt-size": "XL",
                            "do-you-need-accommodation": "yes",
                            "dietary-requirements": "No pork",
                        }
                    )
                ]
            )
        )
        self.assertEqual(response.status_code, 201)
        answers = {
            row["field_key"]: row["value"] for row in response.data["registrations"][0]["answers"]
        }
        self.assertEqual(answers["t-shirt-size"], "XL")
        self.assertEqual(answers["do-you-need-accommodation"], "Yes")
        self.assertEqual(answers["dietary-requirements"], "No pork")

    def test_a_required_question_must_be_answered(self):
        response = self.post(self.payload(attendees=[self.attendee()]))
        self.assertEqual(response.status_code, 400)
        self.assertIn("attendees.0.t-shirt-size", response.data)

    def test_an_answer_outside_the_options_is_refused(self):
        """A dropdown only aggregates if every answer is one of the choices."""
        response = self.post(
            self.payload(
                attendees=[
                    self.attendee(
                        **{"t-shirt-size": "extra large", "do-you-need-accommodation": "no"}
                    )
                ]
            )
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("Choose one of", str(response.data["attendees.0.t-shirt-size"]))

    def test_an_optional_question_left_blank_stores_nothing(self):
        response = self.post(
            self.payload(
                attendees=[
                    self.attendee(
                        **{"t-shirt-size": "M", "do-you-need-accommodation": "no", "dietary-requirements": ""}
                    )
                ]
            )
        )
        keys = [row["field_key"] for row in response.data["registrations"][0]["answers"]]
        self.assertNotIn("dietary-requirements", keys)

    def test_a_retired_question_is_no_longer_asked_or_required(self):
        self.size.is_active = False
        self.size.save(update_fields=["is_active"])

        response = self.post(
            self.payload(attendees=[self.attendee(**{"do-you-need-accommodation": "no"})])
        )
        self.assertEqual(response.status_code, 201)

    def test_an_answer_to_a_question_this_event_does_not_ask_is_ignored(self):
        """A stale form left open in a tab should still submit."""
        response = self.post(
            self.payload(
                attendees=[
                    self.attendee(
                        **{
                            "t-shirt-size": "M",
                            "do-you-need-accommodation": "no",
                            "a-question-from-last-year": "whatever",
                        }
                    )
                ]
            )
        )
        self.assertEqual(response.status_code, 201)

    def test_each_attendee_answers_for_themselves(self):
        response = self.post(
            self.payload(
                attendees=[
                    {
                        "full_name": "Jane Doe",
                        "category": self.categories["Adult"].pk,
                        "answers": {"t-shirt-size": "M", "do-you-need-accommodation": "yes"},
                    },
                    {
                        "full_name": "John Doe",
                        "category": self.categories["Child"].pk,
                        "answers": {"t-shirt-size": "S", "do-you-need-accommodation": "no"},
                    },
                ]
            )
        )
        self.assertEqual(response.status_code, 201)
        sizes = sorted(
            row["answers"][0]["value"] for row in response.data["registrations"]
        )
        self.assertEqual(sizes, ["M", "S"])

    def test_the_error_names_which_attendee_it_belongs_to(self):
        response = self.post(
            self.payload(
                attendees=[
                    {
                        "full_name": "Jane Doe",
                        "category": self.categories["Adult"].pk,
                        "answers": {"t-shirt-size": "M", "do-you-need-accommodation": "yes"},
                    },
                    {"full_name": "John Doe", "category": self.categories["Child"].pk},
                ]
            )
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("attendees.1.t-shirt-size", response.data)


class FieldKindTests(RegisterCase):
    """Each answer type, cleaned the way its column expects."""

    counter = 0

    def answer(self, kind, value, **field_kwargs):
        # A fresh label each time: the key is derived from it and is unique
        # per event, so reusing one collides on the second call in a test.
        FieldKindTests.counter += 1
        field = CustomField.objects.create(
            event=self.event,
            label=f"Question {FieldKindTests.counter}",
            kind=kind,
            **field_kwargs,
        )
        if kind in CustomField.CHOICE_KINDS:
            for option in ["Sadza", "Rice", "Pasta"]:
                CustomFieldOption.objects.create(field=field, value=option)

        # Acknowledged, because a test that calls this twice would otherwise
        # trip the duplicate warning before reaching the answer being checked.
        response = self.post(
            self.payload(
                acknowledge_duplicates=True,
                attendees=[
                    {
                        "full_name": "Jane Doe",
                        "category": self.categories["Adult"].pk,
                        "answers": {field.key: value},
                    }
                ],
            )
        )
        return response

    def stored(self, response):
        rows = response.data["registrations"][0]["answers"]
        return rows[0]["value"] if rows else ""

    def test_a_phone_answer_is_normalised(self):
        response = self.answer(CustomField.Kind.PHONE, "0772222222")
        self.assertEqual(self.stored(response), "+263772222222")

    def test_an_email_answer_is_lower_cased(self):
        response = self.answer(CustomField.Kind.EMAIL, "Jane@Example.COM")
        self.assertEqual(self.stored(response), "jane@example.com")

    def test_a_bad_email_is_refused(self):
        self.assertEqual(self.answer(CustomField.Kind.EMAIL, "not-an-email").status_code, 400)

    def test_a_number_answer_loses_its_trailing_zero(self):
        response = self.answer(CustomField.Kind.NUMBER, "34.0")
        self.assertEqual(self.stored(response), "34")

    def test_a_number_answer_that_is_not_a_number_is_refused(self):
        self.assertEqual(self.answer(CustomField.Kind.NUMBER, "thirty").status_code, 400)

    def test_a_date_answer_must_be_a_date(self):
        self.assertEqual(self.answer(CustomField.Kind.DATE, "2026-12-08").status_code, 201)
        self.assertEqual(self.answer(CustomField.Kind.DATE, "next Tuesday").status_code, 400)

    def test_checkboxes_store_several_answers_in_the_configured_order(self):
        response = self.answer(CustomField.Kind.CHECKBOX, ["Pasta", "Sadza"])
        self.assertEqual(self.stored(response), "Sadza, Pasta")

    def test_a_checkbox_answer_outside_the_options_is_refused(self):
        self.assertEqual(
            self.answer(CustomField.Kind.CHECKBOX, ["Sadza", "Chips"]).status_code, 400
        )


class StatusLookupTests(RegisterCase):
    """Section 8.6."""

    def setUp(self):
        super().setUp()
        self.post(
            self.payload(
                attendees=[
                    {"full_name": "John Doe", "category": self.categories["Child"].pk},
                    {"full_name": "Mary Doe", "category": self.categories["Child"].pk},
                    {"full_name": "Peter Doe", "category": self.categories["Child"].pk},
                ]
            )
        )
        self.lookup_url = reverse("registrations:status")

    def lookup(self, phone):
        return self.client.post(self.lookup_url, {"phone": phone}, format="json")

    def test_one_number_returns_every_attendee_behind_it(self):
        response = self.lookup("0771234567")
        self.assertEqual(response.data["count"], 3)
        names = sorted(row["attendee_name"] for row in response.data["registrations"])
        self.assertEqual(names, ["John Doe", "Mary Doe", "Peter Doe"])

    def test_any_shape_of_the_number_finds_them(self):
        for shape in ["0771234567", "+263771234567", "263771234567", "+263 77 123 4567"]:
            self.assertEqual(self.lookup(shape).data["count"], 3, shape)

    def test_an_unknown_number_returns_nothing_rather_than_everything(self):
        self.assertEqual(self.lookup("0778888888").data["count"], 0)

    def test_a_number_that_is_not_a_number_is_refused(self):
        self.assertEqual(self.lookup("hello").status_code, 400)

    def test_it_shows_both_statuses(self):
        row = self.lookup("0771234567").data["registrations"][0]
        self.assertEqual(row["status"], "pending")
        self.assertEqual(row["payment_status"], "pending")
        self.assertIn("Pending", row["status_display"])


class OrganiserRegistrationTests(RegisterCase):
    def setUp(self):
        super().setUp()
        self.user = user_with(
            ["events.view", "registrations.view", "registrations.create", "registrations.cancel"],
            all_events=True,
        )
        _token, plain = AccessToken.objects.issue(self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {plain}")
        self.list_url = reverse(
            "events:registration-list", kwargs={"event_id": self.event.pk}
        )

    def test_an_organiser_registers_someone_at_the_desk(self):
        response = self.client.post(self.list_url, self.payload(), format="json")
        self.assertEqual(response.status_code, 201)

        registration = Registration.objects.get()
        self.assertEqual(registration.source, Registration.Source.ORGANISER)
        self.assertEqual(registration.created_by, self.user)

    def test_the_list_is_searchable_by_reference_name_and_number(self):
        reference = self.client.post(
            self.list_url, self.payload(), format="json"
        ).data["registrations"][0]["reference"]

        for term in [reference, "Jane", "0771234567"]:
            response = self.client.get(self.list_url, {"q": term})
            self.assertEqual(response.data["count"], 1, term)

    def test_the_list_is_paginated(self):
        for index in range(5):
            self.client.post(
                self.list_url,
                {
                    "contact": {"full_name": f"Person {index}", "phone": f"07712345{index:02d}"},
                    "attendees": [
                        {"full_name": f"Person {index}", "category": self.categories["Adult"].pk}
                    ],
                },
                format="json",
            )

        response = self.client.get(self.list_url, {"limit": 2})
        self.assertEqual(response.data["count"], 5)
        self.assertEqual(len(response.data["results"]), 2)

    def test_view_does_not_imply_create(self):
        viewer = user_with(
            ["events.view", "registrations.view"],
            all_events=True,
            email="viewer@aogzim.org.zw",
            slug="viewer",
        )
        _token, plain = AccessToken.objects.issue(viewer)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {plain}")

        self.assertEqual(self.client.get(self.list_url).status_code, 200)
        self.assertEqual(
            self.client.post(self.list_url, self.payload(), format="json").status_code, 403
        )

    def test_an_unassigned_event_is_not_reachable(self):
        other, _ = priced_event(code="WS26", name="Winter School")
        officer = user_with(
            ["events.view", "registrations.view"],
            all_events=False,
            email="officer@aogzim.org.zw",
            slug="officer",
        )
        EventUserAssignment.objects.create(event=self.event, user=officer)
        _token, plain = AccessToken.objects.issue(officer)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {plain}")

        allowed = reverse("events:registration-list", kwargs={"event_id": self.event.pk})
        refused = reverse("events:registration-list", kwargs={"event_id": other.pk})
        self.assertEqual(self.client.get(allowed).status_code, 200)
        self.assertEqual(self.client.get(refused).status_code, 403)

    def test_an_organiser_may_register_after_the_window_closed(self):
        """Section 5.3 — an authorised administrator explicitly overrides it."""
        self.event.registration_closes_at = timezone.now() - datetime.timedelta(days=1)
        self.event.save(update_fields=["registration_closes_at"])

        able = user_with(
            ["events.view", "registrations.create", "events.manage_registration"],
            all_events=True,
            email="able@aogzim.org.zw",
            slug="able",
        )
        _token, plain = AccessToken.objects.issue(able)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {plain}")

        self.assertEqual(
            self.client.post(self.list_url, self.payload(), format="json").status_code, 201
        )

    def test_an_organiser_without_that_permission_may_not(self):
        self.event.registration_closes_at = timezone.now() - datetime.timedelta(days=1)
        self.event.save(update_fields=["registration_closes_at"])

        response = self.client.post(self.list_url, self.payload(), format="json")
        self.assertEqual(response.status_code, 409)

    def test_an_organiser_may_not_overfill_the_venue(self):
        """The window may be overridden. Capacity is a fire-safety number."""
        self.event.capacity = 0
        self.event.save(update_fields=["capacity"])

        able = user_with(
            ["events.view", "registrations.create", "events.manage_registration"],
            all_events=True,
            email="able2@aogzim.org.zw",
            slug="able2",
        )
        _token, plain = AccessToken.objects.issue(able)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {plain}")

        response = self.client.post(self.list_url, self.payload(), format="json")
        self.assertEqual(response.status_code, 409)

    def test_cancelling_keeps_the_row_and_records_why(self):
        reference = self.client.post(
            self.list_url, self.payload(), format="json"
        ).data["registrations"][0]["reference"]

        response = self.client.post(
            reverse("registrations:cancel", kwargs={"reference": reference}),
            {"reason": "could not travel"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)

        registration = Registration.objects.get()
        self.assertEqual(registration.status, Registration.Status.CANCELLED)
        self.assertEqual(registration.cancel_reason, "could not travel")

        entry = AuditLog.objects.filter(action="registrations.cancel").first()
        self.assertIn("could not travel", entry.summary)

    def test_cancelling_twice_is_refused(self):
        reference = self.client.post(
            self.list_url, self.payload(), format="json"
        ).data["registrations"][0]["reference"]
        url = reverse("registrations:cancel", kwargs={"reference": reference})

        self.assertEqual(self.client.post(url, {}, format="json").status_code, 200)
        self.assertEqual(self.client.post(url, {}, format="json").status_code, 409)


class RegionApiTests(ApiTestCase):
    def test_regions_come_back_with_their_assemblies(self):
        region = Region.objects.create(name="Masvingo")
        Assembly.objects.create(region=region, name="Mashava Central")
        Assembly.objects.create(region=region, name="Zvishavane")

        response = self.client.get(reverse("org:region-list"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data[0]["assemblies"]), 2)

    def test_inactive_rows_are_not_offered(self):
        region = Region.objects.create(name="Masvingo")
        Assembly.objects.create(region=region, name="Closed", is_active=False)
        Region.objects.create(name="Archived", is_active=False)

        response = self.client.get(reverse("org:region-list"))
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["assemblies"], [])


class PriceLockingTests(RegisterCase):
    def test_a_later_price_change_does_not_reach_back(self):
        """Section 6.2, through the public door this time."""
        reference = self.post().data["registrations"][0]["reference"]

        price = self.event.pricing_periods.get().prices.get(category=self.categories["Adult"])
        price.amount = 35
        price.save(update_fields=["amount"])

        response = self.client.post(
            reverse("registrations:status"), {"phone": "0771234567"}, format="json"
        )
        row = next(
            entry
            for entry in response.data["registrations"]
            if entry["reference"] == reference
        )
        self.assertEqual(row["amount"], "20.00")

    def test_the_period_that_priced_it_is_recorded(self):
        today = timezone.localdate()
        self.event.pricing_periods.all().delete()
        late = make_period(
            self.event,
            "Late",
            starts_on=today - datetime.timedelta(days=1),
            ends_on=today + datetime.timedelta(days=5),
        )
        set_price(late, self.categories["Adult"], 30)

        self.post()
        registration = Registration.objects.get()
        self.assertEqual(registration.pricing_period, late)
        self.assertEqual(int(registration.amount), 30)
        self.assertEqual(registration.priced_on, today)
