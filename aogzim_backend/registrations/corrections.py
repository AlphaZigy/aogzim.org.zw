"""
Correcting somebody's details, with the history kept.

An organiser who fixes "Tendai Moyp" to "Tendai Moyo" is doing their job; the
system's job is to make sure that afterwards anyone can see it happened, who
did it, when and why. So a correction is never a plain save:

* only fields that actually change are touched;
* each change becomes a `Correction` row — before, after, who, when, why —
  which is only ever added to;
* one audit entry covers the whole correction, in the tamper-evident chain;
* a reason is required.

What can be corrected is deliberately short. Names, gender, date of birth,
phone and email, and where the person belongs. Not the category or the price:
those are money, and changing them is a financial adjustment, not a typo.
"""

from django.db import transaction

from common.phone import InvalidPhone, normalise_phone

from .models import Attendee, Correction

# field -> (label, where it lives, attribute)
FIELDS = {
    "attendee_name": ("Name", "attendee", "full_name"),
    "gender": ("Gender", "attendee", "gender"),
    "date_of_birth": ("Date of birth", "attendee", "date_of_birth"),
    "attendee_phone": ("Own phone", "attendee", "phone"),
    "attendee_email": ("Own email", "attendee", "email"),
    "contact_name": ("Contact's name", "contact", "full_name"),
    "contact_email": ("Contact's email", "contact", "email"),
    "region": ("Region", "registration", "region"),
    "assembly": ("Assembly", "registration", "assembly"),
}


class CorrectionRefused(Exception):
    def __init__(self, message, field=None):
        super().__init__(message)
        self.message = message
        self.field = field


def _shown(field, value):
    """How a value reads in the history."""
    if value is None:
        return ""
    if field == "gender":
        return dict(Attendee.Gender.choices).get(value, value)
    if hasattr(value, "name"):
        return value.name
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def _clean(field, value):
    if field in {"attendee_name", "contact_name"}:
        value = " ".join(str(value or "").split())
        if not value:
            raise CorrectionRefused("A name cannot be left empty.", field)
        return value[:150]
    if field == "attendee_phone":
        if not value:
            return ""
        try:
            return normalise_phone(value)
        except InvalidPhone as error:
            raise CorrectionRefused(str(error), field) from error
    if field in {"attendee_email", "contact_email"}:
        return str(value or "").strip().lower()
    return value


@transaction.atomic
def correct(registration, changes, *, user, reason, region_locked=False):
    """
    Applies `changes` ({field: new value}, already validated for type) and
    returns the `Correction` rows written — empty when nothing differed.
    """
    from events.locks import check_open

    # The history rows are written in bulk, which skips the model-level guard,
    # and the name itself lives on the attendee: so ask here, first.
    check_open(registration.event_id)
    reason = " ".join((reason or "").split())
    if not reason:
        raise CorrectionRefused("Say why — the reason stays with the correction.", "reason")

    unknown = set(changes) - set(FIELDS)
    if unknown:
        raise CorrectionRefused(f"Those details cannot be corrected here: {', '.join(sorted(unknown))}.")

    attendee, contact = registration.attendee, registration.contact

    # Where somebody belongs moves together: a new assembly brings its region,
    # and a new region must agree with the assembly.
    if "assembly" in changes and changes["assembly"] is not None and "region" not in changes:
        changes["region"] = changes["assembly"].region
    new_region = changes.get("region", registration.region)
    new_assembly = changes.get("assembly", registration.assembly)
    if "region" in changes and "assembly" not in changes and new_assembly is not None:
        if new_region is None or new_assembly.region_id != new_region.pk:
            changes["assembly"] = new_assembly = None
    if new_assembly is not None and new_region is not None and new_assembly.region_id != new_region.pk:
        raise CorrectionRefused(f"{new_assembly.name} is not in {new_region.name}.", "assembly")
    if region_locked and "region" in changes and getattr(new_region, "pk", None) != registration.region_id:
        raise CorrectionRefused(
            "Moving somebody to another region is for the events team: you look after "
            "your own region's people.",
            "region",
        )

    targets = {"attendee": attendee, "contact": contact, "registration": registration}
    dirty = {"attendee": set(), "contact": set(), "registration": set()}
    rows = []
    for field, raw in changes.items():
        label, where, attribute = FIELDS[field]
        value = _clean(field, raw)
        target = targets[where]
        old = getattr(target, attribute)
        if (old or None) == (value or None):
            continue
        setattr(target, attribute, value)
        dirty[where].add(attribute)
        rows.append(
            Correction(
                registration=registration,
                field=field,
                label=label,
                before=_shown(field, old)[:300],
                after=_shown(field, value)[:300],
                reason=reason[:300],
                made_by=user,
            )
        )

    # The person's own record follows where they belong, so next year's form
    # starts from the corrected answer. This year's registration is the one
    # the reports read.
    if dirty["registration"] & {"region", "assembly"}:
        attendee.region = registration.region
        attendee.assembly = registration.assembly
        dirty["attendee"].update({"region", "assembly"})

    for where, attributes in dirty.items():
        if attributes:
            fields = sorted(attributes)
            if where != "registration":
                fields.append("updated_at")
            targets[where].save(update_fields=fields)

    Correction.objects.bulk_create(rows)
    return rows
