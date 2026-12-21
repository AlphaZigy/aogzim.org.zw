"""
Event configuration: the two switches, the registration window, and pricing.

The pricing tests are the ones worth reading. Section 6 says the member never
types an amount — it is resolved from event, category and date — and section
6.2 says the resolved amount is then locked onto the registration. Both are
easy to write and easy to quietly lose, and losing either shows up first as a
reconciliation that does not balance.
"""

import datetime

from django.utils import timezone

from common.factories import (
    make_category,
    make_event,
    make_period,
    priced_event,
    set_price,
)
from common.testing import ApiTestCase
from events.models import CustomField, Event, PriceUnavailable


class SwitchTests(ApiTestCase):
    """Active/Inactive and Registration Open/Closed are separate questions."""

    def test_active_with_registration_closed_is_a_real_state(self):
        event = make_event(is_active=True, registration_open=False)
        self.assertTrue(event.is_active)
        self.assertFalse(event.accepts_registrations)
        self.assertIn("closed", event.registration_blocked_reason().lower())

    def test_archived_events_do_not_accept_registrations(self):
        event = make_event(is_active=False, registration_open=True)
        self.assertFalse(event.accepts_registrations)

    def test_an_open_event_inside_its_window_accepts(self):
        event = make_event(
            registration_opens_at=timezone.now() - datetime.timedelta(days=1),
            registration_closes_at=timezone.now() + datetime.timedelta(days=1),
        )
        self.assertEqual(event.registration_blocked_reason(), "")

    def test_before_the_window_opens_the_date_is_named(self):
        opens = timezone.now() + datetime.timedelta(days=10)
        event = make_event(registration_opens_at=opens)
        self.assertIn("Registration opens on", event.registration_blocked_reason())

    def test_after_the_window_closes_registration_is_refused(self):
        event = make_event(registration_closes_at=timezone.now() - datetime.timedelta(days=1))
        self.assertFalse(event.accepts_registrations)

    def test_an_administrator_can_override_the_window(self):
        """Section 5.3 — an authorised administrator may take a late one."""
        event = make_event(
            registration_closes_at=timezone.now() - datetime.timedelta(days=1),
            ignore_registration_window=True,
        )
        self.assertEqual(event.registration_blocked_reason(), "")

    def test_capacity_closes_the_event(self):
        from common.factories import make_attendee, make_contact, make_registration

        event, categories = priced_event()
        event.capacity = 1
        event.save(update_fields=["capacity"])

        contact = make_contact()
        make_registration(event, categories["Adult"], make_attendee(contact))

        event.refresh_from_db()
        self.assertTrue(event.is_full)
        self.assertIn("full", event.registration_blocked_reason().lower())

    def test_a_cancelled_registration_frees_its_place(self):
        from common.factories import make_attendee, make_contact, make_registration

        event, categories = priced_event()
        event.capacity = 1
        event.save(update_fields=["capacity"])

        registration = make_registration(
            event, categories["Adult"], make_attendee(make_contact())
        )
        registration.cancel("changed their mind")

        self.assertFalse(Event.objects.get(pk=event.pk).is_full)


class PricingTests(ApiTestCase):
    """The specification's own worked example, section 6.1."""

    def setUp(self):
        super().setUp()
        self.event = make_event()
        self.adult = make_category(self.event, "Adult", order=0)
        self.youth = make_category(self.event, "Youth", order=1)
        self.child = make_category(self.event, "Child", order=2)

        today = timezone.localdate()
        self.early = make_period(
            self.event,
            "Early",
            starts_on=today - datetime.timedelta(days=40),
            ends_on=today - datetime.timedelta(days=11),
        )
        self.normal = make_period(
            self.event,
            "Normal",
            starts_on=today - datetime.timedelta(days=10),
            ends_on=today + datetime.timedelta(days=20),
        )
        self.late = make_period(
            self.event,
            "Late",
            starts_on=today + datetime.timedelta(days=21),
            ends_on=today + datetime.timedelta(days=35),
        )

        for period, prices in [
            (self.early, {self.adult: 20, self.youth: 15, self.child: 10}),
            (self.normal, {self.adult: 25, self.youth: 20, self.child: 15}),
            (self.late, {self.adult: 30, self.youth: 25, self.child: 20}),
        ]:
            for category, amount in prices.items():
                set_price(period, category, amount)

    def test_the_date_picks_the_period(self):
        today = timezone.localdate()
        cases = [
            (today - datetime.timedelta(days=20), "Early", 20),
            (today, "Normal", 25),
            (today + datetime.timedelta(days=25), "Late", 30),
        ]
        for on_date, expected_period, expected_amount in cases:
            amount, period = self.event.resolve_price(self.adult, on_date)
            self.assertEqual(period.name, expected_period, str(on_date))
            self.assertEqual(int(amount), expected_amount, str(on_date))

    def test_the_category_picks_the_price_within_the_period(self):
        for category, expected in [(self.adult, 25), (self.youth, 20), (self.child, 15)]:
            amount, _period = self.event.resolve_price(category)
            self.assertEqual(int(amount), expected, category.name)

    def test_a_free_event_costs_nothing_and_needs_no_configuration(self):
        free = make_event(code="FREE26", name="Free Event", payment_required=False)
        category = make_category(free, "Everyone")
        amount, period = free.resolve_price(category)
        self.assertEqual(amount, 0)
        self.assertIsNone(period)

    def test_a_date_no_period_covers_refuses_rather_than_charging_nothing(self):
        """
        Registering someone for $0 because the pricing lapsed is a financial
        error nobody notices until reconciliation. It has to stop the flow.
        """
        gap = timezone.localdate() + datetime.timedelta(days=200)
        with self.assertRaises(PriceUnavailable):
            self.event.resolve_price(self.adult, gap)

    def test_a_category_with_no_price_in_the_period_refuses(self):
        minister = make_category(self.event, "Minister")
        with self.assertRaises(PriceUnavailable):
            self.event.resolve_price(minister)

    def test_period_for_returns_none_outside_every_period(self):
        self.assertIsNone(
            self.event.period_for(timezone.localdate() + datetime.timedelta(days=200))
        )


class PriceLockingTests(ApiTestCase):
    """Section 6.2 — existing registrations keep the amount they recorded."""

    def test_a_later_price_change_does_not_reach_back(self):
        from common.factories import make_attendee, make_contact, make_registration

        event, categories = priced_event()
        adult = categories["Adult"]
        registration = make_registration(event, adult, make_attendee(make_contact()))
        self.assertEqual(int(registration.amount), 20)

        price = event.pricing_periods.get().prices.get(category=adult)
        price.amount = 35
        price.save(update_fields=["amount"])

        registration.refresh_from_db()
        self.assertEqual(int(registration.amount), 20, "the recorded price moved")

    def test_the_period_it_came_from_is_recorded(self):
        from common.factories import make_attendee, make_contact, make_registration

        event, categories = priced_event()
        registration = make_registration(
            event, categories["Child"], make_attendee(make_contact())
        )
        self.assertIsNotNone(registration.pricing_period)
        self.assertEqual(registration.priced_on, timezone.localdate())


class CustomFieldTests(ApiTestCase):
    def test_the_key_is_derived_from_the_label(self):
        event = make_event()
        field = CustomField.objects.create(event=event, label="T-Shirt Size")
        self.assertEqual(field.key, "t-shirt-size")

    def test_choice_types_are_the_ones_that_take_options(self):
        event = make_event()
        choice = CustomField.objects.create(
            event=event, label="Size", kind=CustomField.Kind.DROPDOWN
        )
        text = CustomField.objects.create(
            event=event, label="Notes", kind=CustomField.Kind.LONG_TEXT
        )
        self.assertTrue(choice.takes_options)
        self.assertFalse(text.takes_options)

    def test_only_checkboxes_take_several_answers(self):
        event = make_event()
        boxes = CustomField.objects.create(
            event=event, label="Meals", kind=CustomField.Kind.CHECKBOX
        )
        radio = CustomField.objects.create(
            event=event, label="Meal", kind=CustomField.Kind.RADIO
        )
        self.assertTrue(boxes.takes_many)
        self.assertFalse(radio.takes_many)

    def test_two_events_can_use_the_same_field_key(self):
        first = make_event(code="A26", name="A")
        second = make_event(code="B26", name="B")
        CustomField.objects.create(event=first, label="T-Shirt Size")
        CustomField.objects.create(event=second, label="T-Shirt Size")
        self.assertEqual(CustomField.objects.filter(key="t-shirt-size").count(), 2)


class EventTests(ApiTestCase):
    def test_the_code_is_stored_upper_case(self):
        self.assertEqual(make_event(code="nyc26").code, "NYC26")

    def test_the_slug_comes_from_the_name(self):
        self.assertEqual(make_event(name="National Assembly 2026").slug, "national-assembly-2026")
