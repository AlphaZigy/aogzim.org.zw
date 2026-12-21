"""
One way to put an amount into a response.

`Sum()` over a DecimalField comes back as a `Decimal` on PostgreSQL and MySQL
and as something int-shaped on SQLite, so `str()` on an aggregate gives
"30.00" on one database and "30" on another. Thirty dollars rendered as "30"
reads as a count, and the difference only shows up on whichever database
nobody tested on.

So every amount that leaves this system goes through here.
"""

from decimal import Decimal, InvalidOperation


def as_amount(value):
    """A money value as a two-decimal string. `None` and rubbish become 0.00."""
    if value is None or value == "":
        return "0.00"
    try:
        return f"{Decimal(str(value)):.2f}"
    except (InvalidOperation, ValueError, TypeError):
        return "0.00"
