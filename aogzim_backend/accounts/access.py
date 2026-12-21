"""
The authorisation check, in one place.

The specification's rule is short enough to quote:

    Access = Role Permission  AND  Event Assignment (where the resource is
    event-scoped)

and section 11.1 is blunt about where it has to be evaluated: "Hiding revenue
in React is not security." The frontend hides controls a user cannot use so the
interface is honest; this module is what actually decides.

Everything here takes an explicit `event`. A view that forgets to pass one gets
the unscoped answer, which is why the DRF permission classes in
`accounts/api.py` make the event an attribute of the view rather than something
each handler remembers to supply.
"""

from django.core.cache import cache

from .permissions import EVENT_SCOPED

# Long enough to spare the database on a dashboard that checks a dozen
# permissions per page load, short enough that revoking a role is felt within
# the minute rather than at the end of a shift. `forget` clears it immediately
# whenever roles or assignments change, so this is a backstop, not the plan.
CACHE_SECONDS = 60


def _cache_key(user_id):
    return f"rbac:grants:{user_id}"


def forget(user):
    """Drops the cached grants for a user. Call after any change to them."""
    user_id = getattr(user, "pk", user)
    if user_id:
        cache.delete(_cache_key(user_id))


def grants(user):
    """
    What this user may do, as `(codes, all_events)`.

    `codes` is every permission code across their roles; `all_events` is true
    when at least one of those roles is exempt from per-event assignment.
    """
    if user is None or not getattr(user, "is_authenticated", False) or not user.is_active:
        return frozenset(), False

    cached = cache.get(_cache_key(user.pk))
    if cached is not None:
        return frozenset(cached[0]), cached[1]

    codes = set()
    all_events = False
    roles = (
        user.user_roles.select_related("role")
        .prefetch_related("role__permissions")
        .all()
    )
    for user_role in roles:
        role = user_role.role
        all_events = all_events or role.all_events
        codes.update(permission.code for permission in role.permissions.all())

    cache.set(_cache_key(user.pk), (sorted(codes), all_events), CACHE_SECONDS)
    return frozenset(codes), all_events


def assigned_event_ids(user):
    """The events this user has been explicitly assigned to."""
    # Imported here rather than at module scope: `events` depends on
    # `accounts` for its author and assignment foreign keys, so importing it
    # the other way round at import time is a cycle. The dependency only needs
    # to exist at call time, so this is where it lives.
    from events.models import EventUserAssignment

    return set(
        EventUserAssignment.objects.filter(user=user).values_list("event_id", flat=True)
    )


def has_permission(user, code, event=None):
    """
    Whether `user` may do `code`, optionally against one event.

    A superuser passes everything — that account is the way back in when the
    role configuration itself is wrong.

    Passing `event=None` for an event-scoped permission answers "could this
    user do it to *some* event", which is the right question for showing a
    section at all. It is the wrong question for acting on a particular event,
    and callers that act must pass the event.
    """
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    if not user.is_active:
        return False
    if user.is_superuser:
        return True

    codes, all_events = grants(user)
    if code not in codes:
        return False

    if event is None or code not in EVENT_SCOPED or all_events:
        return True

    event_id = getattr(event, "pk", event)
    return event_id in assigned_event_ids(user)


def visible_events(user, queryset):
    """
    Narrows an Event queryset to what this user may see.

    The counterpart to `has_permission` for lists: without it, a Registration
    Officer assigned to two events would be told "forbidden" one event at a
    time instead of simply not being shown the third.
    """
    if user is None or not getattr(user, "is_authenticated", False) or not user.is_active:
        return queryset.none()
    if user.is_superuser:
        return queryset

    codes, all_events = grants(user)
    if "events.view" not in codes:
        return queryset.none()
    if all_events:
        return queryset
    return queryset.filter(pk__in=assigned_event_ids(user))


def permission_map(user, event=None):
    """
    Every catalogue code with a true/false answer, for the frontend.

    Sent once at sign-in so React can hide what the user cannot use. It is a
    convenience for the interface and carries no authority — every endpoint
    re-checks.
    """
    from .permissions import CODES

    return {code: has_permission(user, code, event) for code in CODES}
