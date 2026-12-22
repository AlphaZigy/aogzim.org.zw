"""
The registrations list, to take away.

The spreadsheet carries everything, including the answers to the event's own
questions, for organisers who sort and count. The PDF is the printed list for
a desk or a bus: one line a person, grouped by region, on the letterhead.
"""

from collections import OrderedDict
from itertools import groupby

from common import documents
from common.documents import amount, local


def _answers(registrations):
    """Every question asked, in the order first met, as {key: label}."""
    questions = OrderedDict()
    for registration in registrations:
        for value in registration.field_values.all():
            questions.setdefault(value.field_key, value.field_label or value.field_key)
    return questions


def _filters_line(filters):
    if not filters:
        return "Everybody on the list."
    names = {"status": "status", "payment_status": "payment", "category": "category",
             "region": "region", "q": "search"}
    return "Filtered by " + ", ".join(f"{names.get(k, k)} = {v}" for k, v in filters.items()) + "."


def registrations_spreadsheet(registrations, *, event, entry, user, reference, filters):
    questions = _answers(registrations)
    columns = [
        ("Reference", 15), ("Name", 26), ("Gender", 8), ("Date of birth", 12),
        ("Category", 16), ("Region", 18), ("Assembly", 22), ("Own phone", 15),
        ("Contact", 24), ("Contact phone", 15), ("Status", 11), ("Payment", 14),
        ("Amount", 10), ("Currency", 9), ("Registered", 17), ("Entered by", 20),
        ("Corrections", 11),
    ] + [(label, 20) for label in questions.values()]

    rows = []
    for r in registrations:
        answers = {value.field_key: value.value for value in r.field_values.all()}
        rows.append([
            r.reference, r.attendee.full_name, r.attendee.get_gender_display(),
            r.attendee.date_of_birth, r.category.name,
            r.region.name if r.region else "", r.assembly.name if r.assembly else "",
            r.attendee.phone, r.contact.full_name, r.contact.phone,
            r.get_status_display(), r.get_payment_status_display(), r.amount, r.currency,
            r.created_at,
            r.created_by.get_full_name() if r.created_by else "Self-registered",
            getattr(r, "correction_count", 0) or 0,
        ] + [answers.get(key, "") for key in questions])

    return documents.spreadsheet(
        title="Registrations", event=event, reference=reference, entry=entry, user=user,
        columns=columns, rows=rows, sheet="Registrations",
    )


def registrations_pdf(registrations, *, event, entry, user, reference, filters):
    def build(kit):
        story = [
            kit.p("Registrations", kit.title),
            kit.p(
                f"{event.name}"
                + (f"  ·  {documents.event_dates(event)}" if event.starts_on else "")
                + (f"  ·  {event.venue}" if event.venue else ""),
                kit.small,
            ),
            kit.p(f"{len(registrations)} people. {_filters_line(filters)} "
                  f"As at {local(entry.created_at if entry else None)}.", kit.small),
            kit.space(6),
        ]
        if not registrations:
            story.append(kit.p("Nobody matches."))
            return story

        number = 0
        for region, group in groupby(
            registrations, key=lambda r: r.region.name if r.region else "No region given"
        ):
            group = list(group)
            story.append(kit.p(f"{region} — {len(group)}", kit.heading))
            rows = []
            for r in group:
                number += 1
                rows.append([
                    str(number),
                    kit.two_lines(r.attendee.full_name, r.reference),
                    r.category.name,
                    r.assembly.name if r.assembly else "",
                    kit.two_lines(r.contact.full_name, r.contact.phone),
                    r.get_status_display(),
                    f"{r.get_payment_status_display()}"
                    + (f" · {r.currency} {amount(r.amount)}" if r.amount else ""),
                ])
            story.append(kit.table(
                ["#", "Name", "Category", "Assembly", "Contact", "Status", "Payment"],
                rows, [0.05, 0.22, 0.1, 0.16, 0.2, 0.1, 0.17],
            ))
        return story

    return documents.pdf(
        title="Registrations",
        event=event,
        reference=reference,
        entry=entry,
        user=user,
        build=build,
    )
