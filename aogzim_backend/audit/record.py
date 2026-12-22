"""
Writing audit entries.

One function, called at the point of the decision rather than from a signal.
Signals would catch more, but they cannot say *why* something changed, and a
log of field diffs with no intent is not an audit trail — "status: pending ->
cancelled" does not tell a treasurer that the member phoned to withdraw.

Failing to write an entry must never fail the action that was being audited.
An organiser taking cash at a registration desk should not be told the payment
failed because the log table was locked; the entry is logged to the error log
instead, where it is a fault to fix rather than a member turned away.
"""

import logging

from .chain import append
from .models import AuditLog

logger = logging.getLogger(__name__)


def client_ip(request):
    if request is None:
        return None
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR") or None


def record(action, summary, *, actor=None, request=None, event=None, target=None, changes=None):
    """
    Writes one entry and returns it, or None if it could not be written.

    `target` is any model instance; its type, primary key and string form are
    stored, so the entry still names what was touched after the row is gone.
    """
    if actor is None and request is not None:
        candidate = getattr(request, "user", None)
        if candidate is not None and getattr(candidate, "is_authenticated", False):
            actor = candidate

    fields = {
        "action": action[:60],
        "summary": summary[:300],
        "actor": actor,
        "actor_label": (getattr(actor, "get_full_name", lambda: "")() or "System")[:200],
        "actor_ref": str(actor.pk) if actor is not None and actor.pk is not None else "",
        "event": event,
        "event_ref": str(event.pk) if event is not None and event.pk is not None else "",
        "changes": changes or {},
        "ip": client_ip(request),
        "user_agent": (request.META.get("HTTP_USER_AGENT", "") if request else "")[:300],
    }

    if target is not None:
        fields["target_type"] = target.__class__.__name__[:60]
        fields["target_id"] = str(getattr(target, "pk", ""))[:40]
        fields["target_label"] = str(target)[:200]

    try:
        return append(AuditLog(**fields))
    except Exception:  # noqa: BLE001 - logged, never raised into the caller
        logger.exception("Could not write audit entry: %s", summary)
        return None


def diff(before, after, fields):
    """
    `{"field": [old, new]}` for the fields that actually changed.

    Takes two dicts rather than two model instances so the caller decides what
    "before" means — usually values read before a serializer was saved.
    """
    changed = {}
    for field in fields:
        old, new = before.get(field), after.get(field)
        if old != new:
            changed[field] = [_plain(old), _plain(new)]
    return changed


def _plain(value):
    """JSON-safe. Decimals and dates are the ones that come up."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)
