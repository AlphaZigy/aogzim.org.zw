"""
One canonical form for a phone number.

The same delegate will type 0771234567, +263 77 123 4567, 263771234567 and
077 123 4567 on different days. Stored verbatim these are four different
strings, so "have you already registered?" answers no four times and the
status lookup finds nothing. Everything is normalised to E.164 on the way in,
which makes the unique constraint and the lookup both work on plain equality.
"""

ZIMBABWE = "263"
MIN_NATIONAL_DIGITS = 9


class InvalidPhone(ValueError):
    pass


def normalise_phone(raw, default_country=ZIMBABWE):
    """
    Returns the number as +<country><subscriber>.

    Anything already carrying an international prefix keeps its own country
    code — the church has visitors, and rewriting a South African number to
    +263 would be worse than storing it as typed.
    """
    text = str(raw or "").strip()
    if not text:
        raise InvalidPhone("Enter a phone number.")

    plus = text.startswith("+")
    digits = "".join(character for character in text if character.isdigit())

    if not digits:
        raise InvalidPhone("Enter a phone number.")

    if plus:
        national = digits
    elif digits.startswith("00"):
        national = digits[2:]
    elif digits.startswith(default_country):
        national = digits
    elif digits.startswith("0"):
        national = default_country + digits.lstrip("0")
    else:
        national = default_country + digits

    subscriber = national[len(default_country):] if national.startswith(default_country) else national
    if len(subscriber) < MIN_NATIONAL_DIGITS - 1 or len(national) < MIN_NATIONAL_DIGITS:
        raise InvalidPhone("Enter a full phone number, including the area or network code.")

    return "+" + national


def try_normalise(raw, default_country=ZIMBABWE):
    """
    Normalise if we can, otherwise hand back what was typed.

    For `Model.save()`, where the job is to keep stored numbers consistent no
    matter which door they came in by — the API, the admin, a shell, an import.
    Rejecting bad input is the serializer's job; refusing to save at all here
    would turn a typo in the admin into a crash.
    """
    try:
        return normalise_phone(raw, default_country)
    except InvalidPhone:
        return (raw or "").strip()
