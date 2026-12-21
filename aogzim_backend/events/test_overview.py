"""
The year-at-a-glance dashboard.

Two groups of tests carry the weight.

**The comparisons are like for like.** Eight months of this year against
twelve of last reports a collapse that has not happened, every year until
December. Both the counts and the money are cut off at the same day.

**The attention list is right.** It is the part of a dashboard that is
actually used, and every rule in it corresponds to a way an event quietly
stops taking registrations.

Every test runs against a **fixed clock**. This module is nothing but date
arithmetic — leads, cut-offs, "closes in 3 days" — and a suite that reads the
real calendar is a suite that passes in September and fails in January.
"""

import datetime
from unittest import mock

from django.urls import reverse
from django.utils import timezone

from accounts.models import AccessToken
from common.factories import make_attendee, make_contact, make_registration, priced_event
from common.testing import ApiTestCase
from events.models import Event, EventUserAssignment, PricingPeriod
from events.models import series_of
from events.overview import compile_for, same_point_last_year
from events.test_api import user_with
from payments.models import Payment, PaymentItem
from registrations.models import Registration

# The day every test in this module believes it is.
TODAY = datetime.date(2026, 9, 4)
YEAR = TODAY.year

_real_localdate = timezone.localdate


class SeriesTests(ApiTestCase):
    """What links this year's convention to last year's."""

    def test_a_trailing_year_is_stripped(self):
        self.assertEqual(
            series_of("National Youth Convention 2026"), "national-youth-convention"
        )
        self.assertEqual(
            series_of("National Youth Convention 2025"), "national-youth-convention"
        )

    def test_a_year_inside_the_name_is_left_alone(self):
        self.assertEqual(series_of("Camp 2000 Choir"), "camp-2000-choir")

    def test_a_name_with_no_year_is_its_own_series(self):
        self.assertEqual(series_of("Winter School"), "winter-school")

    def test_it_is_set_on_save(self):
        event = Event.objects.create(code="NA26", name="National Assembly 2026")
        self.assertEqual(event.series, "national-assembly")

    def test_an_explicit_series_is_not_overwritten(self):
        event = Event.objects.create(
            code="NA26", name="National Assembly 2026", series="the-big-one"
        )
        self.assertEqual(event.series, "the-big-one")

    def test_clearing_it_re_derives_from_the_name(self):
        event = Event.objects.create(code="NA26", name="National Assembly 2026")
        event.series = ""
        event.save()
        self.assertEqual(event.series, "national-assembly")


class OverviewCase(ApiTestCase):
    """Fixed clock, and the boilerplate for building a year of events."""

    def setUp(self):
        super().setUp()
        self.today = TODAY
        self.year = YEAR
        self.noon = timezone.make_aware(datetime.datetime.combine(TODAY, datetime.time(12)))
        self._people = 0

        def localdate(value=None, tz=None):
            # Only the argument-less call is "now"; `localdate(a_datetime)` must
            # keep converting, or "closes in 3 days" is computed from nothing.
            return TODAY if value is None else _real_localdate(value, tz)

        for target, replacement in (
            ("django.utils.timezone.localdate", localdate),
            ("django.utils.timezone.now", lambda: self.noon),
        ):
            patcher = mock.patch(target, replacement)
            patcher.start()
            self.addCleanup(patcher.stop)

    # --- building ----------------------------------------------------------

    def event_for(self, year, *, name="National Assembly", month=3, day=15, **extra):
        """One event of a given year, priced and ready to register against."""
        suffix = extra.pop("suffix", "")
        event, categories = priced_event(
            code=f"{name[:3].upper()}{str(year)[2:]}{suffix}", name=f"{name} {year}"
        )
        event.starts_on = datetime.date(year, month, day)
        event.ends_on = event.starts_on + datetime.timedelta(days=3)
        for field, value in extra.items():
            setattr(event, field, value)
        event.save()

        # The factory's period covers the real today. Widen it, so a price
        # resolves whatever date the test is pretending it is.
        PricingPeriod.objects.filter(event=event).update(
            starts_on=datetime.date(year - 2, 1, 1), ends_on=datetime.date(year + 2, 12, 31)
        )
        return event, categories

    def register(self, event, categories, when, count=1, category="Adult", contact=None):
        """`count` registrations on a given date, one household each by default."""
        rows = []
        for _ in range(count):
            self._people += 1
            household = contact or make_contact(
                f"Person {self._people}", f"07719{self._people:05d}"
            )
            registration = make_registration(
                event, categories[category], make_attendee(household, f"Person {self._people}")
            )
            Registration.objects.filter(pk=registration.pk).update(
                created_at=timezone.make_aware(
                    datetime.datetime.combine(when, datetime.time(9))
                )
            )
            rows.append(Registration.objects.get(pk=registration.pk))
        return rows

    def pay(self, event, registrations, when):
        payment = Payment.objects.create(
            event=event,
            contact=registrations[0].contact,
            amount=sum(row.amount for row in registrations),
            method=Payment.Method.CASH,
        )
        for row in registrations:
            PaymentItem.objects.create(payment=payment, registration=row, amount=row.amount)
        payment.mark_paid(
            when=timezone.make_aware(datetime.datetime.combine(when, datetime.time(10)))
        )
        return payment

    def report(self, include_finance=True):
        return compile_for(
            Event.objects.all(), year=self.year, include_finance=include_finance
        )


class LikeForLikeTests(OverviewCase):
    """The trap this dashboard must not fall into."""

    def setUp(self):
        super().setUp()
        self.cutoff = same_point_last_year(TODAY, YEAR - 1)

        self.now, self.now_categories = self.event_for(self.year, month=3)
        self.then, self.then_categories = self.event_for(self.year - 1, month=3)

        self.register(self.now, self.now_categories, TODAY - datetime.timedelta(days=30), 10)
        self.register(
            self.then, self.then_categories, self.cutoff - datetime.timedelta(days=30), 8
        )
        # Six more last year that arrived *after* this point in the calendar —
        # a point this year has not reached yet.
        self.register(
            self.then, self.then_categories, self.cutoff + datetime.timedelta(days=20), 6
        )

    def test_the_previous_year_is_cut_off_at_the_same_day(self):
        headline = self.report()["headline"]["registrations"]

        self.assertEqual(headline["now"], 10)
        self.assertEqual(headline["then"], 8, "last year was counted past today's date")
        self.assertEqual(headline["change"], 25)

    def test_the_comparison_date_is_reported(self):
        """The reader has to be able to see what "last year" meant."""
        self.assertEqual(self.report()["headline"]["compared_to"], self.cutoff.isoformat())

    def test_households_are_cut_off_the_same_way(self):
        headline = self.report()["headline"]["households"]
        self.assertEqual((headline["now"], headline["then"]), (10, 8))

    def test_money_is_cut_off_the_same_way(self):
        self.pay(self.now, list(self.now.registrations.all())[:5], TODAY)
        self.pay(
            self.then,
            list(self.then.registrations.order_by("created_at"))[:4],
            self.cutoff - datetime.timedelta(days=10),
        )
        self.pay(
            self.then,
            list(self.then.registrations.order_by("-created_at"))[:3],
            self.cutoff + datetime.timedelta(days=20),
        )

        finance = self.report()["finance"]
        self.assertEqual(finance["collected"], "100.00")
        self.assertEqual(
            finance["previous_collected"], "80.00", "last year's later payments were counted"
        )
        self.assertEqual(finance["change"], 25)
        self.assertEqual(finance["compared_to"], self.cutoff.isoformat())

    def test_outstanding_is_expected_less_collected(self):
        self.pay(self.now, list(self.now.registrations.all())[:5], TODAY)

        finance = self.report()["finance"]
        self.assertEqual(finance["expected"], "200.00")
        self.assertEqual(finance["collected"], "100.00")
        self.assertEqual(finance["outstanding"], "100.00")
        self.assertEqual(finance["collected_share"], 50)

    def test_a_cancelled_registration_is_not_counted(self):
        Registration.objects.filter(event=self.now).update(status=Registration.Status.CANCELLED)
        self.assertEqual(self.report()["headline"]["registrations"]["now"], 0)

    def test_no_previous_year_reports_no_comparison_rather_than_a_number(self):
        """
        "No comparison" and "no change" are different statements, and +100%
        because last year did not exist is lying with arithmetic.
        """
        Registration.objects.filter(event=self.then).delete()
        headline = self.report()["headline"]["registrations"]

        self.assertEqual(headline["then"], 0)
        self.assertIsNone(headline["change"])

    def test_29_february_does_not_crash_the_comparison(self):
        self.assertEqual(
            same_point_last_year(datetime.date(2024, 2, 29), 2023), datetime.date(2023, 2, 28)
        )


class HeadlineTests(OverviewCase):
    def test_archived_events_still_count_towards_the_year(self):
        """
        A finished convention gets archived. A dashboard reporting "1 event" in
        a year that ran three of them is simply wrong.
        """
        self.event_for(self.year, name="Winter School", month=2, is_active=False)
        self.event_for(self.year, name="Summer School", month=8, is_active=False)
        self.event_for(self.year, name="Assembly", month=12)
        self.event_for(self.year - 1, name="Winter School", month=2, is_active=False)

        headline = self.report()["headline"]
        self.assertEqual(headline["events"], 3, "the archived events were dropped")
        self.assertEqual(headline["upcoming"], 1)
        self.assertEqual(headline["open_now"], 1, "an archived event cannot be open")

    def test_households_deduplicate_by_contact(self):
        """One phone number, one family, however many people it registers."""
        event, categories = self.event_for(self.year)
        contact = make_contact("Jane Doe", "0771234567")
        for name in ["John", "Mary", "Peter"]:
            make_registration(event, categories["Child"], make_attendee(contact, name))

        headline = self.report()["headline"]
        self.assertEqual(headline["registrations"]["now"], 3)
        self.assertEqual(headline["households"]["now"], 1)

    def test_an_empty_year_does_not_divide_by_zero(self):
        report = self.report()
        self.assertEqual(report["headline"]["events"], 0)
        self.assertIsNone(report["headline"]["registrations"]["change"])
        self.assertIsNone(report["finance"]["collected_share"])
        self.assertEqual(report["attention"], [])

    def test_by_month_covers_the_whole_year_both_years(self):
        event, categories = self.event_for(self.year, month=3)
        self.register(event, categories, datetime.date(self.year, 3, 2), 4)

        months = self.report()["by_month"]
        self.assertEqual(len(months), 12)
        self.assertEqual([row["label"] for row in months][:3], ["Jan", "Feb", "Mar"])
        self.assertEqual(months[2]["registrations"], 4)
        self.assertEqual(sum(row["registrations"] for row in months), 4)
        self.assertEqual(len(self.report()["by_month_previous"]), 12)

    def test_monthly_money_follows_the_finance_permission(self):
        """
        Withholding the `finance` block while leaving twelve monthly totals in
        the trend chart would be a permission that only looks enforced.
        """
        event, categories = self.event_for(self.year, month=3)
        rows = self.register(event, categories, datetime.date(self.year, 3, 2), 4)
        self.pay(event, rows, datetime.date(self.year, 3, 3))

        with_money = self.report()["by_month"][2]
        self.assertEqual(with_money["collected"], "80.00")

        for row in self.report(include_finance=False)["by_month"]:
            self.assertNotIn("collected", row)


class AttentionTests(OverviewCase):
    """Each rule is a way an event quietly stops taking registrations."""

    def items(self):
        return {item["title"]: item for item in self.report()["attention"]}

    def test_an_open_event_with_no_categories_is_serious(self):
        event, _ = self.event_for(self.year, month=12)
        event.categories.all().delete()

        item = self.items()["No categories"]
        self.assertEqual(item["level"], "serious")
        self.assertEqual(item["event"], event.pk)
        self.assertIn("being refused", item["detail"])
        self.assertEqual(item["action"], "Add a category")

    def test_an_open_paid_event_with_no_price_today_is_serious(self):
        event, _ = self.event_for(self.year, month=12)
        PricingPeriod.objects.filter(event=event).delete()

        item = self.items()["No price for today"]
        self.assertEqual(item["level"], "serious")
        self.assertEqual(item["action"], "Add a pricing period")

    def test_a_free_event_with_no_pricing_is_not_flagged(self):
        event, _ = self.event_for(self.year, month=12, payment_required=False)
        PricingPeriod.objects.filter(event=event).delete()
        self.assertNotIn("No price for today", self.items())

    def test_a_closed_event_with_no_price_is_not_flagged(self):
        """Nothing is being refused if nothing is being attempted."""
        event, _ = self.event_for(self.year, month=12, registration_open=False)
        PricingPeriod.objects.filter(event=event).delete()
        self.assertNotIn("No price for today", self.items())

    def test_a_full_event_is_serious(self):
        event, categories = self.event_for(self.year, month=12, capacity=2)
        self.register(event, categories, TODAY, 2)

        item = self.items()["Full"]
        self.assertEqual(item["level"], "serious")
        self.assertIn("Nobody else can register", item["detail"])

    def test_a_nearly_full_event_is_a_warning(self):
        event, categories = self.event_for(self.year, month=12, capacity=10)
        self.register(event, categories, TODAY, 9)

        item = self.items()["Nearly full"]
        self.assertEqual(item["level"], "warning")
        self.assertIn("1 places left of 10", item["detail"])

    def test_a_half_full_event_is_not_flagged(self):
        event, categories = self.event_for(self.year, month=12, capacity=10)
        self.register(event, categories, TODAY, 4)
        self.assertEqual(self.items(), {})

    def test_registration_closing_soon_is_flagged(self):
        self.event_for(
            self.year,
            month=12,
            registration_closes_at=self.noon + datetime.timedelta(days=3),
        )
        item = self.items()["Registration closes soon"]
        self.assertEqual(item["level"], "warning")
        self.assertIn("3 days", item["detail"])
        # The row links to the event editor, so the action has to be something
        # doable there — not "send a reminder", which the portal cannot do.
        self.assertEqual(item["action"], "Extend the date if more are expected")

    def test_closing_today_says_today_rather_than_in_0_days(self):
        self.event_for(
            self.year, month=12, registration_closes_at=self.noon + datetime.timedelta(hours=6)
        )
        self.assertEqual(self.items()["Registration closes soon"]["detail"], "Closes today.")

    def test_a_deadline_far_off_is_not_flagged(self):
        self.event_for(
            self.year,
            month=12,
            registration_closes_at=self.noon + datetime.timedelta(days=90),
        )
        self.assertNotIn("Registration closes soon", self.items())

    def test_an_event_starting_soon_with_nobody_registered_is_flagged(self):
        start = TODAY + datetime.timedelta(days=20)
        self.event_for(self.year, month=start.month, day=start.day, registration_open=False)

        item = self.items()["Starts soon, registration closed"]
        self.assertEqual(item["level"], "warning")
        self.assertIn("In 20 days", item["detail"])
        self.assertEqual(item["action"], "Open registration")

    def test_an_archived_event_is_never_flagged(self):
        event, _ = self.event_for(self.year, month=12, is_active=False)
        event.categories.all().delete()
        self.assertEqual(self.items(), {})

    def test_the_most_serious_comes_first(self):
        full, categories = self.event_for(self.year, month=12, capacity=1)
        self.register(full, categories, TODAY, 1)
        self.event_for(
            self.year,
            name="Winter School",
            month=11,
            registration_closes_at=self.noon + datetime.timedelta(days=2),
        )

        levels = [item["level"] for item in self.report()["attention"]]
        self.assertEqual(levels[0], "serious")
        self.assertEqual(
            levels,
            sorted(levels, key=lambda level: {"serious": 0, "warning": 1, "info": 2}[level]),
        )

    def test_every_item_says_what_to_do(self):
        event, _ = self.event_for(self.year, month=12)
        event.categories.all().delete()
        for item in self.report()["attention"]:
            self.assertTrue(item["action"], f"{item['title']} has no action")
            self.assertTrue(item["name"])


class UpcomingTests(OverviewCase):
    def test_it_is_ordered_by_how_soon_and_carries_the_fill_rate(self):
        far = TODAY + datetime.timedelta(days=50)
        near = TODAY + datetime.timedelta(days=10)
        self.event_for(self.year, name="Later Thing", month=far.month, day=far.day)
        soon, categories = self.event_for(
            self.year, name="Sooner Thing", month=near.month, day=near.day, capacity=20
        )
        self.register(soon, categories, TODAY, 5)

        rows = self.report()["upcoming_events"]
        self.assertEqual([row["name"] for row in rows], ["Sooner Thing 2026", "Later Thing 2026"])
        self.assertEqual(rows[0]["days_to_go"], 10)
        self.assertEqual(rows[0]["share"], 0.25)
        self.assertIsNone(rows[1]["share"], "no capacity means no fill rate, not 0%")

    def test_a_past_event_is_not_upcoming(self):
        self.event_for(self.year, month=1)
        self.assertEqual(self.report()["upcoming_events"], [])

    def test_a_blocked_event_says_why(self):
        start = TODAY + datetime.timedelta(days=10)
        self.event_for(self.year, month=start.month, day=start.day, registration_open=False)

        row = self.report()["upcoming_events"][0]
        self.assertFalse(row["open"])
        self.assertEqual(row["blocked_reason"], "Registration for this event is closed.")


class PerEventTests(OverviewCase):
    def test_a_future_event_is_compared_at_the_same_lead_time(self):
        """
        Comparing a half-open event's total against a finished one says
        nothing. The honest question is how many had registered last year with
        the same number of days still to go.
        """
        start = TODAY + datetime.timedelta(days=40)
        now, now_categories = self.event_for(self.year, month=start.month, day=start.day)
        then, then_categories = self.event_for(self.year - 1, month=start.month, day=start.day)
        last_start = then.starts_on

        self.register(now, now_categories, TODAY, 5)
        # Last year: three before the same lead time, four in the rush after.
        self.register(then, then_categories, last_start - datetime.timedelta(days=50), 3)
        self.register(then, then_categories, last_start - datetime.timedelta(days=10), 4)

        row = next(r for r in self.report()["events"] if r["id"] == now.pk)
        self.assertFalse(row["past"])
        self.assertTrue(row["previous"]["at_same_lead"])
        self.assertEqual(row["previous"]["registered"], 3, "the whole of last year was counted")
        self.assertEqual(row["change"], 67)

    def test_a_finished_event_is_compared_on_final_totals(self):
        now, now_categories = self.event_for(self.year, month=1)
        then, then_categories = self.event_for(self.year - 1, month=1)
        self.register(now, now_categories, datetime.date(self.year, 1, 5), 12)
        self.register(then, then_categories, datetime.date(self.year - 1, 1, 5), 10)

        row = next(r for r in self.report()["events"] if r["id"] == now.pk)
        self.assertTrue(row["past"])
        self.assertFalse(row["previous"]["at_same_lead"])
        self.assertEqual(row["previous"]["registered"], 10)
        self.assertEqual(row["change"], 20)

    def test_an_event_with_no_previous_edition_has_no_comparison(self):
        now, _ = self.event_for(self.year, name="Brand New Thing", month=6)
        row = next(r for r in self.report()["events"] if r["id"] == now.pk)
        self.assertNotIn("previous", row)
        self.assertNotIn("change", row)

    def test_last_years_events_are_not_listed_as_this_years(self):
        self.event_for(self.year, month=6)
        self.event_for(self.year - 1, month=6)
        self.assertEqual(
            [row["name"] for row in self.report()["events"]], ["National Assembly 2026"]
        )

    def test_money_per_event_is_absent_without_the_permission(self):
        event, categories = self.event_for(self.year, month=6)
        self.register(event, categories, TODAY, 3)

        row = self.report(include_finance=False)["events"][0]
        for key in ["expected", "collected", "outstanding"]:
            self.assertNotIn(key, row)

    def test_money_per_event_adds_up(self):
        event, categories = self.event_for(self.year, month=6)
        rows = self.register(event, categories, TODAY, 3)
        self.pay(event, rows[:2], TODAY)

        row = self.report()["events"][0]
        self.assertEqual(row["expected"], "60.00")
        self.assertEqual(row["collected"], "40.00")
        self.assertEqual(row["outstanding"], "20.00")


class RegionTests(OverviewCase):
    def test_registrations_without_a_region_are_counted_as_not_given(self):
        event, categories = self.event_for(self.year, month=6)
        self.register(event, categories, TODAY, 3)

        self.assertEqual(self.report()["regions"], [{"label": "Not given", "count": 3}])

    def test_the_tail_says_what_it_is(self):
        """
        This row sits in a list of place names, so "4 more" on its own reads
        as a region called "4 more".
        """
        from org.models import Region

        event, categories = self.event_for(self.year, month=6)
        for number in range(10):
            region = Region.objects.create(name=f"Region {number}")
            rows = self.register(event, categories, TODAY, 10 - number)
            Registration.objects.filter(
                pk__in=[row.pk for row in rows]
            ).update(region=region)

        labels = [row["label"] for row in self.report()["regions"]]
        self.assertEqual(len(labels), 9, "eight regions and one tail")
        self.assertEqual(labels[-1], "2 other regions")


class ApiTests(OverviewCase):
    def setUp(self):
        super().setUp()
        self.event, self.categories = self.event_for(self.year, month=6)
        self.register(self.event, self.categories, TODAY, 3)
        self.url = reverse("events:overview")

    def sign_in(self, user):
        _token, plain = AccessToken.objects.issue(user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {plain}")
        return user

    def test_it_needs_a_signed_in_caller(self):
        self.assertEqual(self.client.get(self.url).status_code, 401)

    def test_reports_view_is_required(self):
        self.sign_in(user_with(["events.view"], all_events=True))
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_money_is_absent_without_reports_financial(self):
        self.sign_in(user_with(["events.view", "reports.view"], all_events=True))
        data = self.client.get(self.url).data

        self.assertIn("headline", data)
        self.assertNotIn("finance", data)
        self.assertNotIn("collected", str(data), "money leaked through another block")

    def test_money_is_present_with_it(self):
        self.sign_in(
            user_with(
                ["events.view", "reports.view", "reports.financial"],
                all_events=True,
                email="finance@aogzim.org.zw",
                slug="finance",
            )
        )
        data = self.client.get(self.url).data
        self.assertIn("finance", data)
        self.assertEqual(data["finance"]["expected"], "60.00")

    def test_it_only_counts_events_this_person_can_see(self):
        other, other_categories = self.event_for(self.year, name="Somewhere Else", month=7)
        self.register(other, other_categories, TODAY, 9)

        officer = user_with(
            ["events.view", "reports.view"],
            all_events=False,
            email="officer@aogzim.org.zw",
            slug="officer",
        )
        EventUserAssignment.objects.create(event=self.event, user=officer)
        self.sign_in(officer)

        data = self.client.get(self.url).data
        self.assertEqual(data["headline"]["registrations"]["now"], 3)
        self.assertEqual([row["id"] for row in data["events"]], [self.event.pk])
