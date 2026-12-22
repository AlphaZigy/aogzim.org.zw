"""
Closed books stay closed.

When the treasurer closes an event's books, its money and its registrations
are final: the close-out report has been signed against them. This module
makes that true at the bottom of the stack, on the models themselves, rather
than in each screen — a screen forgotten, a script, or the system console
editing a row would otherwise reopen a closed account without anyone deciding
to.

Every save and delete of the records below checks its event. Writes that skip
model signals (`bulk_create`, `QuerySet.update`) must call `check_open`
themselves — registrations/corrections.py does; payment items and collection
amounts are only ever written right after their parent, which is checked. A refused change
raises `BooksClosed`; the API turns that into a 409 with words a treasurer
understands (see `exception_handler`). Loading a backup (`raw` saves) is let
through, because a restore must put back exactly what was there.

Reopening is deliberate: only the system administrator can, with a reason,
and it is audited (events/books.py).
"""

from django.db.models.signals import pre_delete, pre_save
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler


class BooksClosed(Exception):
    def __init__(self, event):
        self.event = event
        who = event.books_closed_by.get_full_name() if event.books_closed_by_id else "the treasurer"
        when = timezone.localtime(event.books_closed_at).strftime("%d %B %Y")
        self.message = (
            f"The books of {event.name} were closed by {who} on {when}. Its payments, "
            "registrations and spending can no longer change."
        )
        super().__init__(self.message)


def _event_of(instance):
    """The event a record belongs to, by the shortest way to it."""
    model = type(instance).__name__
    if model in {"Payment", "Registration", "Collection", "Donation", "BudgetLine", "BudgetTarget"}:
        return instance.event_id
    if model == "ReceivingNumber":
        return instance.event_id  # None for the church-wide number: never locked
    if model in {"PaymentItem", "PaymentTransaction"}:
        return _id(instance, "payment", "event_id")
    if model == "Correction":
        return _id(instance, "registration", "event_id")
    if model == "CollectionAmount":
        return _id(instance, "collection", "event_id")
    if model == "Payout":
        return _id(instance, "line", "event_id")
    return None


def _id(instance, relation, field):
    related_id = getattr(instance, f"{relation}_id", None)
    if related_id is None:
        return None
    return type(instance)._meta.get_field(relation).related_model.objects.filter(
        pk=related_id
    ).values_list(field, flat=True).first()


def check_open(event_id):
    if not event_id:
        return
    from .models import Event

    event = (
        Event.objects.filter(pk=event_id, books_closed_at__isnull=False)
        .select_related("books_closed_by")
        .first()
    )
    if event is not None:
        raise BooksClosed(event)


def _guard(sender, instance, raw=False, **kwargs):
    if raw:
        return
    check_open(_event_of(instance))


GUARDED = [
    ("payments", "Payment"),
    ("payments", "PaymentItem"),
    ("payments", "PaymentTransaction"),
    ("payments", "ReceivingNumber"),
    ("registrations", "Registration"),
    ("registrations", "Correction"),
    ("finance", "Collection"),
    ("finance", "CollectionAmount"),
    ("finance", "Donation"),
    ("finance", "BudgetLine"),
    ("finance", "Payout"),
    ("finance", "BudgetTarget"),
]


def connect():
    from django.apps import apps

    for app_label, model_name in GUARDED:
        model = apps.get_model(app_label, model_name)
        pre_save.connect(_guard, sender=model, dispatch_uid=f"books-closed-save-{model_name}")
        pre_delete.connect(_guard, sender=model, dispatch_uid=f"books-closed-delete-{model_name}")


def exception_handler(exc, context):
    if isinstance(exc, BooksClosed):
        return Response(
            {"detail": exc.message, "code": "books_closed"}, status=status.HTTP_409_CONFLICT
        )
    return drf_exception_handler(exc, context)
