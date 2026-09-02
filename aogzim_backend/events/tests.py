from datetime import date, timedelta


from django.urls import reverse
from django.utils import timezone
from common.testing import ApiTestCase

from events.models import Event, Registration


def make_event(slug="mashava-ultra-2026", **overrides):
    return Event.objects.create(
        slug=slug,
        title="Mashava Ultra 2026",
        venue="Mashava Showgrounds",
        starts_on=date(2026, 12, 10),
        ends_on=date(2026, 12, 14),
        **{"status": Event.Status.OPEN, **overrides},
    )


class EventVisibilityTests(ApiTestCase):
    @classmethod
    def setUpTestData(cls):
        make_event()
        make_event(slug="youth-camp", status=Event.Status.CLOSED)
        make_event(slug="not-announced", status=Event.Status.DRAFT)

    def test_drafts_are_invisible_to_the_website(self):
        response = self.client.get(reverse("events:event-list"))
        self.assertEqual({row["slug"] for row in response.data}, {"mashava-ultra-2026", "youth-camp"})

    def test_a_draft_cannot_be_reached_by_guessing_its_slug(self):
        response = self.client.get(reverse("events:event-detail", kwargs={"slug": "not-announced"}))
        self.assertEqual(response.status_code, 404)

    def test_detail_says_which_questions_to_ask(self):
        Event.objects.filter(slug="mashava-ultra-2026").update(asks_dietary=True, asks_medical=False)
        response = self.client.get(reverse("events:event-detail", kwargs={"slug": "mashava-ultra-2026"}))
        self.assertTrue(response.data["asks"]["dietary"])
        self.assertFalse(response.data["asks"]["medical"])


class RegistrationTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.event = make_event()
        self.url = reverse("events:event-register", kwargs={"slug": self.event.slug})

    def register(self, **overrides):
        return self.client.post(
            self.url, {"full_name": "Tafadzwa Moyo", "phone": "0771234567", **overrides}, format="json"
        )

    def test_registering_returns_a_reference_to_quote_at_the_gate(self):
        response = self.register()
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["reference"], Registration.objects.get().reference)
        self.assertEqual(len(response.data["reference"]), 6)

    def test_references_avoid_characters_that_are_misread_aloud(self):
        for index in range(10):
            self.register(phone=f"07712345{index:02d}", full_name=f"Person {index}")
        for reference in Registration.objects.values_list("reference", flat=True):
            self.assertFalse(set(reference) & set("IO01"), f"{reference} contains an ambiguous character")

    def test_the_same_number_in_a_different_format_is_still_a_duplicate(self):
        """The bug this guards: one person registering four times, four ways."""
        self.register()
        for typed in ["+263771234567", "077 123 4567", "263771234567", "771234567"]:
            with self.subTest(typed=typed):
                response = self.register(phone=typed)
                self.assertEqual(response.status_code, 400)
                self.assertIn("phone", response.data)
        self.assertEqual(Registration.objects.count(), 1)

    def test_someone_already_registered_is_not_told_the_event_is_full(self):
        self.register()
        Event.objects.filter(pk=self.event.pk).update(capacity=1)
        response = self.register(phone="+263771234567")
        self.assertIn("phone", response.data)

    def test_a_full_event_turns_new_delegates_away(self):
        Event.objects.filter(pk=self.event.pk).update(capacity=1)
        self.register()
        response = self.register(phone="0712000111", full_name="Anna Dube")
        self.assertEqual(response.status_code, 400)
        self.assertIn("full", str(response.data))

    def test_a_cancelled_delegate_frees_their_place(self):
        Event.objects.filter(pk=self.event.pk).update(capacity=1)
        self.register()
        Registration.objects.update(status=Registration.Status.CANCELLED)
        self.assertEqual(self.register(phone="0712000111").status_code, 201)

    def test_registration_closes_on_its_date(self):
        Event.objects.filter(pk=self.event.pk).update(
            registration_closes=timezone.now() - timedelta(days=1)
        )
        self.assertEqual(self.register().status_code, 400)

    def test_a_closed_event_takes_no_registrations(self):
        Event.objects.filter(pk=self.event.pk).update(status=Event.Status.CLOSED)
        self.assertEqual(self.register().status_code, 400)

    def test_leaving_before_arriving_is_rejected(self):
        response = self.register(arrival_date="2026-12-14", departure_date="2026-12-10")
        self.assertEqual(response.status_code, 400)
        self.assertIn("departure_date", response.data)

    def test_honeypot_rejects(self):
        self.assertEqual(self.register(website="spam").status_code, 400)
        self.assertFalse(Registration.objects.exists())


class StatusLookupTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.event = make_event()
        self.url = reverse("events:registration-status")
        self.client.post(
            reverse("events:event-register", kwargs={"slug": self.event.slug}),
            {"full_name": "Tafadzwa Moyo", "phone": "0771234567"},
            format="json",
        )

    def test_found_however_the_number_is_typed(self):
        for typed in ["0771234567", "+263771234567", "263 77 123 4567", "077-123-4567"]:
            with self.subTest(typed=typed):
                response = self.client.post(self.url, {"phone": typed}, format="json")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.data["registrations"][0]["full_name"], "Tafadzwa Moyo")

    def test_unknown_number_is_a_clean_404(self):
        response = self.client.post(self.url, {"phone": "0719999999"}, format="json")
        self.assertEqual(response.status_code, 404)
        self.assertFalse(response.data["found"])

    def test_nonsense_is_a_400_not_a_404(self):
        self.assertEqual(self.client.post(self.url, {"phone": "123"}, format="json").status_code, 400)

    def test_cancelled_registrations_are_not_reported_as_live(self):
        Registration.objects.update(status=Registration.Status.CANCELLED)
        self.assertEqual(self.client.post(self.url, {"phone": "0771234567"}, format="json").status_code, 404)

    def test_the_lookup_gives_away_no_contact_details(self):
        """It takes only a phone number, so it must not return an address book."""
        Registration.objects.update(email="private@example.com", medical_notes="asthma")
        response = self.client.post(self.url, {"phone": "0771234567"}, format="json")
        body = str(response.data)
        self.assertNotIn("private@example.com", body)
        self.assertNotIn("asthma", body)
