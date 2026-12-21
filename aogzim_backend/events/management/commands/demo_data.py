"""
Two years of the church's actual calendar, for looking at the dashboard.

    python manage.py demo_data            # this year and last
    python manage.py demo_data --wipe     # clear the demo first

The six recurring events, in the months they really run, with registrations
that behave the way registrations behave: a slow start, a rush in the fortnight
before the deadline, families arriving on one phone number, a few cancellations,
and payment that lags registration.

**Everything it creates is marked.** Every event code ends in `-DEMO` and
`--wipe` removes exactly those, so this can never be mistaken for real data or
tangled up with it.

Deliberately *not* a fixture. A fixture would freeze the dates, and a dashboard
whose "days to go" is negative and whose comparison is against a year that has
not happened tells you nothing about how it looks in use.
"""

import datetime
import random

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from common.console import use_utf8
from common.phone import try_normalise
from events.models import (
    CategoryPrice,
    CustomField,
    CustomFieldOption,
    Event,
    EventCategory,
    PricingPeriod,
)
from org.models import Assembly, Region
from payments.models import Payment, PaymentItem
from registrations.models import Attendee, Contact, Registration, RegistrationFieldValue

MARK = "-DEMO"

# The two places the church actually gathers. Named rather than written out at
# each event so that demo data cannot quietly invent a venue: every event below
# has to pick one of these.
MASHAVA = "Mashava National Convention Centre"
GWERU = "Mkoba 16, Gweru"

# The church's calendar, in the months these actually run — which is what
# decides whether the dashboard shows an event as finished, open or still to
# come. As of the middle of the year only the last two are still ahead.
CALENDAR = [
    {
        "name": "National Youth Convention",
        "code": "NYC",
        "month": 5,
        "day": 6,
        "days": 5,
        "size": 420,
        "capacity": 600,
        "department": "National Youth Department",
        "prices": {"Adult": 20, "Youth": 15, "Child": 10},
        "venue": MASHAVA,
    },
    {
        "name": "National Passover Mothers Convention",
        "code": "NPMC",
        "month": 4,
        "day": 3,
        "days": 4,
        "size": 380,
        "capacity": 500,
        "department": "Women's Ministry",
        "prices": {"Adult": 25, "Youth": 18, "Child": 10},
        "venue": MASHAVA,
    },
    {
        "name": "Winter School",
        "code": "WS",
        "month": 6,
        "day": 22,
        "days": 12,
        "size": 160,
        "capacity": 220,
        "department": "Bible College",
        "prices": {"Adult": 60, "Youth": 45, "Child": 30},
        "venue": GWERU,
    },
    {
        "name": "Summer School",
        "code": "SS",
        "month": 8,
        "day": 10,
        "days": 10,
        "size": 140,
        "capacity": 220,
        "department": "Bible College",
        "prices": {"Adult": 60, "Youth": 45, "Child": 30},
        "venue": GWERU,
    },
    {
        "name": "National Men's and Girls Convention",
        "code": "NMGC",
        "month": 10,
        "day": 14,
        "days": 4,
        "size": 300,
        "capacity": 450,
        "department": "Men's Fellowship",
        "prices": {"Adult": 22, "Youth": 16, "Child": 10},
        "venue": MASHAVA,
    },
    {
        "name": "National Assembly",
        "code": "NA",
        "month": 12,
        "day": 2,
        "days": 5,
        "size": 520,
        "capacity": 900,
        "department": "General Secretary",
        "prices": {"Delegate": 40, "Minister": 30, "Observer": 20},
        "venue": MASHAVA,
    },
]

STRUCTURE = {
    "Greater Mashonaland": ["Highfield", "Mbare", "Glen View", "Chitungwiza", "Epworth"],
    "Manicaland North": ["Mutare Central", "Rusape", "Nyanga"],
    "Manicaland South": ["Chipinge", "Chimanimani", "Birchenough"],
    "Masvingo": ["Mashava Central", "Zvishavane", "Chiredzi", "Masvingo Town"],
    "Bulawayo": ["Nkulumane", "Luveve", "Pumula", "Cowdray Park"],
    "Gokwe": ["Gokwe Centre", "Nembudziya"],
    "Mashonaland West": ["Chinhoyi", "Kariba", "Karoi"],
    "Matebeleland North": ["Hwange", "Lupane"],
    "Matebeleland South": ["Gwanda", "Beitbridge"],
}

FIRST = [
    "Tendai", "Rudo", "Farai", "Chipo", "Tapiwa", "Nyasha", "Kudzai", "Simbarashe",
    "Anesu", "Tatenda", "Blessing", "Munashe", "Rutendo", "Takudzwa", "Vimbai",
    "Panashe", "Tinashe", "Shamiso", "Nokuthula", "Sibusiso", "Thandeka", "Mthokozisi",
    "Privilege", "Memory", "Gift", "Praise", "Tanaka", "Ropafadzo",
]
LAST = [
    "Moyo", "Ncube", "Chikafu", "Dube", "Sibanda", "Mpofu", "Marufu", "Zulu", "Banda",
    "Mutasa", "Chirwa", "Nyoni", "Mangwiro", "Zvobgo", "Madziva", "Gumbo", "Chidzikwe",
]
SIZES = ["S", "M", "L", "XL", "XXL"]


class Command(BaseCommand):
    help = "Create two years of demo events, registrations and payments"

    def add_arguments(self, parser):
        parser.add_argument(
            "--wipe", action="store_true", help="Remove the existing demo data first."
        )
        parser.add_argument(
            "--years", type=int, default=2, help="How many years back to generate."
        )
        parser.add_argument("--seed", type=int, default=7, help="Random seed.")

    @transaction.atomic
    def handle(self, *args, **options):
        use_utf8(self.stdout, self.stderr)
        random.seed(options["seed"])

        if options["wipe"]:
            self.wipe()

        self.structure()
        today = timezone.localdate()
        years = [today.year - offset for offset in range(options["years"] - 1, -1, -1)]

        for year in years:
            for spec in CALENDAR:
                self.build(spec, year, today)

        self.stdout.write(
            self.style.SUCCESS(
                f"\n{Event.objects.filter(code__endswith=MARK).count()} demo events, "
                f"{Registration.objects.filter(event__code__endswith=MARK).count()} registrations, "
                f"{Payment.objects.filter(event__code__endswith=MARK).count()} payments.\n"
            )
        )
        self.stdout.write("Remove it all again with:  python manage.py demo_data --wipe\n")

    # ------------------------------------------------------------------

    def wipe(self):
        events = Event.objects.filter(code__endswith=MARK)
        contacts = Contact.objects.filter(registrations__event__in=events).distinct()

        PaymentItem.objects.filter(payment__event__in=events).delete()
        Payment.objects.filter(event__in=events).delete()
        RegistrationFieldValue.objects.filter(registration__event__in=events).delete()
        Registration.objects.filter(event__in=events).delete()
        Attendee.objects.filter(contact__in=contacts).delete()
        contacts.delete()
        removed = events.count()
        events.delete()

        self.stdout.write(f"Removed {removed} demo event(s) and everything under them.\n")

    def structure(self):
        """Regions and assemblies, if they are not there already."""
        for name, assemblies in STRUCTURE.items():
            region, _ = Region.objects.get_or_create(name=name)
            for assembly in assemblies:
                Assembly.objects.get_or_create(region=region, name=assembly)

    def build(self, spec, year, today):
        code = f"{spec['code']}{str(year)[2:]}{MARK}"
        if Event.objects.filter(code=code).exists():
            return

        starts = datetime.date(year, spec["month"], spec["day"])
        ends = starts + datetime.timedelta(days=spec["days"] - 1)
        past = ends < today

        opens = starts - datetime.timedelta(days=120)
        closes = starts - datetime.timedelta(days=5)

        event = Event.objects.create(
            code=code,
            name=f"{spec['name']} {year}",
            description=(
                f"{spec['name']} for {year}. Registration through your assembly or "
                "online; bring your own bedding."
            ),
            venue=spec["venue"],
            department=spec["department"],
            contact_phone="+263242621390",
            contact_email="info@aogzim.org.zw",
            starts_on=starts,
            ends_on=ends,
            capacity=spec["capacity"],
            registration_opens_at=timezone.make_aware(
                datetime.datetime.combine(opens, datetime.time(8, 0))
            ),
            registration_closes_at=timezone.make_aware(
                datetime.datetime.combine(closes, datetime.time(23, 59))
            ),
            # A finished event is archived and closed; one still ahead is
            # active, and open only if today is inside its window.
            is_active=not past,
            registration_open=not past and opens <= today <= closes,
        )

        categories = {}
        for order, (name, amount) in enumerate(spec["prices"].items()):
            categories[name] = EventCategory.objects.create(
                event=event, name=name, order=order
            )

        # Early, Normal, Late — the specification's own worked example, and the
        # reason a dashboard can show what the pricing period did to the rush.
        windows = [
            ("Early", opens, starts - datetime.timedelta(days=60), 1.0),
            ("Normal", starts - datetime.timedelta(days=59), starts - datetime.timedelta(days=21), 1.25),
            ("Late", starts - datetime.timedelta(days=20), closes, 1.5),
        ]
        periods = []
        for order, (name, begins, finishes, multiplier) in enumerate(windows):
            period = PricingPeriod.objects.create(
                event=event, name=name, starts_on=begins, ends_on=finishes, order=order
            )
            periods.append(period)
            for label, base in spec["prices"].items():
                CategoryPrice.objects.create(
                    period=period,
                    category=categories[label],
                    amount=round(base * multiplier),
                )

        size = CustomField.objects.create(
            event=event, label="T-Shirt Size", kind=CustomField.Kind.DROPDOWN,
            required=True, order=0,
        )
        for order, value in enumerate(SIZES):
            CustomFieldOption.objects.create(field=size, value=value, order=order)

        accommodation = CustomField.objects.create(
            event=event, label="Do you need accommodation?",
            kind=CustomField.Kind.YES_NO, required=True, order=1,
        )
        diet = CustomField.objects.create(
            event=event, label="Dietary requirements",
            help_text="Leave blank if none.", order=2,
        )

        self.register(event, spec, categories, periods, size, accommodation, diet, opens, closes, today)

        state = "past" if past else ("open" if event.registration_open else "upcoming")
        self.stdout.write(
            f"  {event.name:46} {state:9} "
            f"{event.registrations.exclude(status='cancelled').count():4} registered"
        )

    def register(self, event, spec, categories, periods, size, accommodation, diet, opens, closes, today):
        """
        Registrations shaped the way real ones arrive.

        A slow trickle after opening, a bump when each pricing period is about
        to end, and a rush in the last fortnight. Growth of a few percent
        year on year, so the comparison has something honest to show.
        """
        year_factor = 1.0 if event.starts_on.year == today.year else 0.88
        target = int(spec["size"] * year_factor * random.uniform(0.9, 1.1))

        if today < opens:
            return

        # The distribution is drawn across the *whole* registration window and
        # then truncated at today. That is what makes a still-open event look
        # half-registered rather than fully registered early: fitting the whole
        # year's target into the elapsed weeks would have the dashboard report
        # an event running a thousand per cent ahead of last year, which is an
        # artefact of the generator rather than anything about the event.
        span = max((closes - opens).days, 1)
        names = set()

        made = 0
        attempts = 0
        while made < target and attempts < target * 12:
            attempts += 1

            # Weighted towards the end of the window: most people register in
            # the fortnight before the deadline, whatever the deadline is.
            position = random.random() ** 0.45
            when_date = opens + datetime.timedelta(days=int(position * span))
            if when_date > today:
                # Would have happened in the future. Not a retry — skipping it
                # is exactly what leaves an open event partly registered.
                made += 1
                continue

            surname = random.choice(LAST)
            # Normalised before the lookup, because `Contact.save` normalises
            # too — searching on the raw 07… form never matches an existing
            # row and then collides with it on insert.
            phone = try_normalise(f"07{random.choice('137')}{random.randint(1000000, 9999999)}")
            if phone in names:
                continue
            names.add(phone)

            contact, created = Contact.objects.get_or_create(
                phone=phone,
                defaults={
                    "full_name": f"{random.choice(FIRST)} {surname}",
                    "email": "" if random.random() < 0.55 else f"{surname.lower()}@example.com",
                },
            )
            if not created:
                continue

            region = random.choice(list(Region.objects.all()))
            assemblies = list(region.assemblies.all())
            assembly = random.choice(assemblies) if assemblies else None

            household = random.choices([1, 2, 3, 4], weights=[58, 24, 12, 6])[0]
            when = timezone.make_aware(
                datetime.datetime.combine(
                    when_date, datetime.time(random.randint(6, 21), random.randint(0, 59))
                )
            )
            period = next(
                (p for p in periods if p.starts_on <= when_date <= p.ends_on), periods[-1]
            )

            group = []
            for index in range(household):
                if made >= target:
                    break
                label = list(categories)[0] if index == 0 else random.choice(list(categories))
                category = categories[label]
                price = period.prices.filter(category=category).first()

                attendee = Attendee.objects.create(
                    contact=contact,
                    full_name=f"{random.choice(FIRST)} {surname}",
                    gender=random.choice(["male", "female"]),
                    region=region,
                    assembly=assembly,
                    is_contact_person=index == 0,
                )
                registration = Registration.objects.create(
                    event=event, attendee=attendee, contact=contact, category=category,
                    region=region, assembly=assembly,
                    amount=price.amount if price else 0,
                    currency=event.currency, pricing_period=period, priced_on=when_date,
                    source=random.choices(
                        [Registration.Source.SELF, Registration.Source.ORGANISER],
                        weights=[72, 28],
                    )[0],
                )
                Registration.objects.filter(pk=registration.pk).update(created_at=when)
                registration.created_at = when

                RegistrationFieldValue.objects.create(
                    registration=registration, field=size, field_key=size.key,
                    field_label=size.label,
                    value=random.choices(SIZES, weights=[10, 28, 30, 20, 12])[0],
                )
                RegistrationFieldValue.objects.create(
                    registration=registration, field=accommodation,
                    field_key=accommodation.key, field_label=accommodation.label,
                    value=random.choices(["Yes", "No"], weights=[62, 38])[0],
                )
                if random.random() < 0.12:
                    RegistrationFieldValue.objects.create(
                        registration=registration, field=diet, field_key=diet.key,
                        field_label=diet.label,
                        value=random.choice(["Vegetarian", "No pork", "Diabetic", "Gluten free"]),
                    )

                group.append(registration)
                made += 1

            self.settle(event, contact, group, when, today)

        # A few people always drop out.
        for registration in event.registrations.order_by("?")[: max(1, target // 40)]:
            registration.cancel(random.choice(
                ["could not travel", "ill", "double booked", "no transport"]
            ))

    def settle(self, event, contact, group, when, today):
        """
        Payment, lagging registration the way it does.

        A finished event is nearly all settled; one still open has a tail of
        people who registered and have not paid, which is the number an
        accountant actually looks at.
        """
        if not group:
            return

        finished = event.ends_on < today
        likelihood = 0.94 if finished else 0.62
        if random.random() > likelihood:
            return

        # Cash at the desk dominates, which is what the church actually does.
        method = random.choices(
            [Payment.Method.CASH, Payment.Method.ONLINE, Payment.Method.BANK],
            weights=[68, 24, 8],
        )[0]

        paid_at = when + datetime.timedelta(
            days=random.choices([0, 1, 3, 9, 20], weights=[46, 18, 16, 12, 8])[0],
            hours=random.randint(0, 10),
        )
        if paid_at.date() > today:
            return

        payment = Payment.objects.create(
            event=event, contact=contact, method=method,
            amount=sum(registration.amount for registration in group),
            currency=event.currency,
        )
        for registration in group:
            PaymentItem.objects.create(
                payment=payment, registration=registration, amount=registration.amount
            )
        payment.mark_paid(when=paid_at)
        Payment.objects.filter(pk=payment.pk).update(paid_at=paid_at, created_at=paid_at)
