"""
The audit log as a chain.

Every entry is numbered (`seq`, 1, 2, 3 … with no gaps) and carries
`hash = HMAC(key, previous entry's hash + this entry's contents)`. Change one
word of an old entry, or remove one, and from that point on the hashes no
longer follow — `verify()` names the first entry where it stops adding up.

Why keyed: a plain hash could be recomputed by anyone who edits the database,
rewriting every later entry to match. With a key that lives in the server's
environment rather than the database, editing the database is not enough.

What the key cannot stop is someone who holds it (the developer) rebuilding
the whole chain. That is what the seal is for: `audit_seal` sends the latest
entry's number and hash to people outside the server every day. A rebuilt
chain produces different hashes, and the emailed ones no longer match.

The hash covers what an entry *says* — the names and labels copied onto it —
and not the foreign keys, which the database clears when a user or event is
deleted. `actor_ref` and `event_ref` keep the ids as plain text for the same
reason.
"""

import hashlib
import hmac
import json
from dataclasses import dataclass
from datetime import UTC

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.ipv6 import clean_ipv6_address

# The "previous hash" of the first entry.
GENESIS = "0" * 64

# What the hash covers. Changing this list changes every hash: it is fixed.
HASHED_FIELDS = (
    "seq",
    "created_at",
    "actor_ref",
    "actor_label",
    "action",
    "summary",
    "event_ref",
    "target_type",
    "target_id",
    "target_label",
    "changes",
    "ip",
    "user_agent",
)


def _ip(value):
    """The IP as the database stores it: IPv6 is normalised on save."""
    if value and ":" in value:
        try:
            return clean_ipv6_address(value)
        except ValidationError:
            pass
    return str(value) if value else ""


def payload(entry):
    """One entry's contents, as a fixed string. Works on historical models too."""
    data = {}
    for field in HASHED_FIELDS:
        value = getattr(entry, field)
        if field == "created_at":
            value = value.astimezone(UTC).isoformat(timespec="microseconds")
        elif field == "ip":
            value = _ip(value)
        elif value is None:
            value = ""
        data[field] = value
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(previous_hash, entry, key=None):
    key = (key if key is not None else settings.AUDIT_CHAIN_KEY).encode()
    message = f"{previous_hash}\n{payload(entry)}".encode()
    return hmac.new(key, message, hashlib.sha256).hexdigest()


def plain_json(value):
    """
    What `value` will be after a round trip through the database.

    The hash is taken before the row is saved and checked after it is read
    back, so the two must be the same: tuples become lists, number keys become
    strings, and anything else (a Decimal, a date) becomes its text.
    """
    return json.loads(json.dumps(value or {}, default=str))


def append(entry, attempts=5):
    """
    Numbers, links and saves one new entry.

    Two requests writing at once can both read the same last entry; the
    unique `seq` refuses the second, which reads again and retries. Each try
    is a savepoint, so a retry inside a caller's transaction is safe.
    """
    from .models import AuditLog

    entry.changes = plain_json(entry.changes)
    entry.created_at = timezone.now()
    for attempt in range(attempts):
        try:
            with transaction.atomic():
                last = (
                    AuditLog.objects.select_for_update()
                    .order_by("-seq")
                    .only("seq", "hash")
                    .first()
                )
                entry.seq = last.seq + 1 if last else 1
                entry.prev_hash = last.hash if last else GENESIS
                entry.hash = digest(entry.prev_hash, entry)
                entry.save(force_insert=True)
                return entry
        except IntegrityError:
            entry.pk = None
            if attempt == attempts - 1:
                raise
    return None  # pragma: no cover - the loop returns or raises


@dataclass
class Verdict:
    ok: bool
    checked: int
    head_seq: int = 0
    head_hash: str = GENESIS
    broken_at: int | None = None
    problem: str = ""

    def sentence(self):
        if self.ok:
            return f"All {self.checked:,} entries check out. Latest is #{self.head_seq}."
        return f"Broken at entry #{self.broken_at}: {self.problem}"


def verify(queryset=None):
    """
    Walks the chain from the start and stops at the first fault.

    Three faults are possible, and each means something different:

    - a number is missing: an entry was deleted;
    - an entry no longer matches its own hash: it was edited;
    - an entry does not point at the one before it: entries were reordered
      or one was replaced wholesale.

    Removing the newest entries leaves a shorter chain that still adds up;
    only comparison with an emailed seal shows that (see `check_seal`).
    """
    from .models import AuditLog

    rows = queryset if queryset is not None else AuditLog.objects.all()
    previous = GENESIS
    expected = 1
    for entry in rows.order_by("seq").iterator(chunk_size=2000):
        if entry.seq != expected:
            return Verdict(False, expected - 1, broken_at=expected,
                           problem=f"entry #{expected} is missing (deleted).")
        if entry.prev_hash != previous:
            return Verdict(False, expected - 1, broken_at=entry.seq,
                           problem="it does not follow on from the entry before it.")
        if digest(previous, entry) != entry.hash:
            return Verdict(False, expected - 1, broken_at=entry.seq,
                           problem="its contents were changed after it was written.")
        previous = entry.hash
        expected += 1
    return Verdict(True, expected - 1, head_seq=expected - 1, head_hash=previous)


def check_seal(seq, hash_value):
    """Does entry `seq` still carry the hash that was emailed for it?"""
    from .models import AuditLog

    entry = AuditLog.objects.filter(seq=seq).only("hash").first()
    if entry is None:
        return False, f"Entry #{seq} no longer exists: the log has been cut short."
    if entry.hash != hash_value.strip().lower():
        return False, f"Entry #{seq} has a different hash now: the log was rewritten."
    return True, f"Entry #{seq} matches the seal."
