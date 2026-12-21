"""
Validating answers to administrator-defined questions.

Section 7 lets an administrator invent a field at any time, which means there
is no serializer that can be written in advance to check it. This module reads
the questions off the event and checks the answers against them at submit time.

Two rules run through it.

**A required question must be answered, and nothing else is required.** The
form is composed at runtime from whatever the administrator configured, so the
only source of truth for "is this needed?" is the `CustomField` row.

**An answer to a choice question must be one of the choices.** Not because a
typo is dangerous, but because the whole point of a dropdown is that the
answers aggregate — "how many XL shirts?" cannot be answered if half the rows
say "extra large".
"""

import datetime
import re

from rest_framework import serializers

from common.phone import InvalidPhone, normalise_phone
from events.models import CustomField

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

TRUE = {"yes", "true", "1", "y", "on"}
FALSE = {"no", "false", "0", "n", "off"}


def active_fields(event):
    """The questions this event is currently asking, in the order set."""
    return list(
        event.custom_fields.filter(is_active=True).prefetch_related("options").order_by("order", "id")
    )


def clean_answers(event, submitted, prefix=""):
    """
    Validates a `{field_key: value}` mapping against an event's questions.

    Returns `[{field, field_key, field_label, value}, …]` ready to be written
    as `RegistrationFieldValue` rows. Raises `serializers.ValidationError`
    keyed by field so the form can show each message against its own question.

    `prefix` names which attendee the errors belong to, because one submission
    can carry three of them.
    """
    submitted = submitted or {}
    if not isinstance(submitted, dict):
        raise serializers.ValidationError({f"{prefix}answers": "Answers must be an object."})

    errors = {}
    cleaned = []

    for field in active_fields(event):
        raw = submitted.get(field.key)
        try:
            value = _clean_one(field, raw)
        except ValueError as error:
            errors[f"{prefix}{field.key}"] = str(error)
            continue

        if value == "" and field.required:
            errors[f"{prefix}{field.key}"] = f"{field.label} is required."
            continue

        # Unanswered optional questions are not stored. An empty row would
        # make "how many people answered this?" wrong, and exports noisier.
        if value == "":
            continue

        cleaned.append(
            {
                "field": field,
                "field_key": field.key,
                "field_label": field.label,
                "value": value,
            }
        )

    # Answers to questions this event does not ask are dropped rather than
    # rejected: a stale form left open in a tab while an administrator retires
    # a question should still submit.
    if errors:
        raise serializers.ValidationError(errors)
    return cleaned


def _clean_one(field, raw):
    """One answer, as text. Raises ValueError with a message for a person."""
    if raw is None:
        return ""

    kind = field.kind

    if kind == CustomField.Kind.CHECKBOX:
        return _clean_checkbox(field, raw)

    value = str(raw).strip()
    if value == "":
        return ""

    if kind in {CustomField.Kind.DROPDOWN, CustomField.Kind.RADIO}:
        allowed = list(field.options.filter(is_active=True).values_list("value", flat=True))
        if value not in allowed:
            raise ValueError(
                f"Choose one of: {', '.join(allowed) if allowed else 'no options configured'}."
            )
        return value

    if kind == CustomField.Kind.YES_NO:
        lowered = value.lower()
        if lowered in TRUE:
            return "Yes"
        if lowered in FALSE:
            return "No"
        raise ValueError("Answer Yes or No.")

    if kind == CustomField.Kind.NUMBER:
        try:
            number = float(value)
        except ValueError as error:
            raise ValueError(f"{field.label} must be a number.") from error
        # Stored without a trailing .0 so an age reads as "34", not "34.0".
        return str(int(number)) if number == int(number) else str(number)

    if kind == CustomField.Kind.EMAIL:
        if not EMAIL.match(value):
            raise ValueError("That is not an email address.")
        return value.lower()

    if kind == CustomField.Kind.PHONE:
        try:
            return normalise_phone(value)
        except InvalidPhone as error:
            raise ValueError(str(error)) from error

    if kind == CustomField.Kind.DATE:
        try:
            datetime.date.fromisoformat(value)
        except ValueError as error:
            raise ValueError("Use the date picker, or write the date as YYYY-MM-DD.") from error
        return value

    if kind == CustomField.Kind.SHORT_TEXT and len(value) > 300:
        raise ValueError("Keep this under 300 characters.")
    if kind == CustomField.Kind.LONG_TEXT and len(value) > 4000:
        raise ValueError("Keep this under 4,000 characters.")

    return value


def _clean_checkbox(field, raw):
    """
    Several answers, stored as a comma-separated string.

    Comma-separated rather than JSON because every export, filter and count in
    this system reads `value` as text, and one column that is sometimes JSON is
    a special case in all of them. The option values are administrator-defined
    and validated against the list, so a comma inside one would be the
    administrator's own doing — worth naming when it happens.
    """
    if isinstance(raw, str):
        chosen = [part.strip() for part in raw.split(",") if part.strip()]
    elif isinstance(raw, (list, tuple)):
        chosen = [str(part).strip() for part in raw if str(part).strip()]
    else:
        raise ValueError("Choose from the options listed.")

    if not chosen:
        return ""

    allowed = list(field.options.filter(is_active=True).values_list("value", flat=True))
    unknown = [choice for choice in chosen if choice not in allowed]
    if unknown:
        raise ValueError(f"Not an option: {', '.join(unknown)}.")

    # Keep the administrator's order rather than the order they were ticked,
    # so two people who chose the same things store the same string.
    return ", ".join(option for option in allowed if option in chosen)
