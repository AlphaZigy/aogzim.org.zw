"""
Builders for test data.

Setting up one registration touches an event, a category, a pricing period, a
price, a contact and an attendee. Written out in every test that needs one,
that boilerplate buries the line the test is actually about.

These live outside `tests.py` so any app can import them without importing
another app's test suite.
"""

import datetime

from django.utils import timezone


def make_event(code="NYC26", name="NYC 2026", **extra):
    from events.models import Event

    defaults = {
        "name": name,
        "is_active": True,
        "registration_open": True,
        "payment_required": True,
        "starts_on": timezone.localdate() + datetime.timedelta(days=60),
    }
    defaults.update(extra)
    return Event.objects.create(code=code, **defaults)


def make_category(event, name="Adult", **extra):
    from events.models import EventCategory

    return EventCategory.objects.create(event=event, name=name, **extra)


def make_period(event, name="Normal", days_before=7, days_after=30, **extra):
    """A pricing period that contains today, unless told otherwise."""
    from events.models import PricingPeriod

    today = timezone.localdate()
    defaults = {
        "starts_on": today - datetime.timedelta(days=days_before),
        "ends_on": today + datetime.timedelta(days=days_after),
    }
    defaults.update(extra)
    return PricingPeriod.objects.create(event=event, name=name, **defaults)


def set_price(period, category, amount):
    from events.models import CategoryPrice

    return CategoryPrice.objects.create(period=period, category=category, amount=amount)


def make_contact(full_name="Jane Doe", phone="0771234567", **extra):
    from registrations.models import Contact

    return Contact.objects.create(full_name=full_name, phone=phone, **extra)


def make_attendee(contact, full_name="John Doe", **extra):
    from registrations.models import Attendee

    return Attendee.objects.create(contact=contact, full_name=full_name, **extra)


def make_registration(event, category, attendee, contact=None, **extra):
    """
    A registration priced the way the real flow prices one.

    Deliberately goes through `Event.resolve_price` rather than taking an
    amount, so a test that changes the pricing configuration sees the same
    resolution the application would.
    """
    from registrations.models import Registration

    contact = contact or attendee.contact
    if "amount" not in extra:
        amount, period = event.resolve_price(category)
        extra["amount"] = amount
        extra["pricing_period"] = period
        extra["priced_on"] = timezone.localdate()
        extra["currency"] = event.currency

    if event.payment_required is False:
        extra.setdefault("payment_status", Registration.PaymentStatus.NOT_REQUIRED)

    return Registration.objects.create(
        event=event, category=category, attendee=attendee, contact=contact, **extra
    )


def priced_event(code="NYC26", prices=None, name=None):
    """
    An event with categories and a current period, ready to register against.

    Returns `(event, {name: category})`. `prices` defaults to the
    specification's own worked example — Adult $20, Youth $15, Child $10.

    The name defaults to the code so that two events in one test do not
    collide on the slug, which is derived from the name.
    """
    prices = prices or {"Adult": 20, "Youth": 15, "Child": 10}
    event = make_event(code=code, name=name or f"{code} Event")
    period = make_period(event)
    categories = {}
    for order, (category_name, amount) in enumerate(prices.items()):
        category = make_category(event, name=category_name, order=order)
        set_price(period, category, amount)
        categories[category_name] = category
    return event, categories
