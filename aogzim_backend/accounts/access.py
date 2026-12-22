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
        cache.delete_many([_cache_key(user_id), _event_cache_key(user_id)])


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


def _event_cache_key(user_id):
    return f"rbac:event-grants:{user_id}"


def event_grants(user):
    """
    What this user may do on each event they are assigned to, through the
    role on the assignment itself.

    `{event_id: (codes, region_scoped)}`. An assignment with no role is
    present with no codes: it still counts as "assigned", which is what lets
    the person's own roles apply there, exactly as before roles were per event.
    """
    if user is None or not getattr(user, "is_authenticated", False) or not user.is_active:
        return {}

    cached = cache.get(_event_cache_key(user.pk))
    if cached is not None:
        return {int(k): (frozenset(v[0]), v[1]) for k, v in cached.items()}

    # Imported here rather than at module scope: `events` depends on
    # `accounts` for its author and assignment foreign keys, so importing it
    # the other way round at import time is a cycle. The dependency only needs
    # to exist at call time, so this is where it lives.
    from events.models import EventUserAssignment

    result = {}
    assignments = (
        EventUserAssignment.objects.filter(user=user)
        .select_related("role")
        .prefetch_related("role__permissions")
    )
    for assignment in assignments:
        role = assignment.role
        codes = {p.code for p in role.permissions.all()} if role else set()
        result[assignment.event_id] = (codes, bool(role and role.region_scoped))

    cache.set(
        _event_cache_key(user.pk),
        {k: (sorted(v[0]), v[1]) for k, v in result.items()},
        CACHE_SECONDS,
    )
    return {k: (frozenset(v[0]), v[1]) for k, v in result.items()}


def assigned_event_ids(user):
    """The events this user has been explicitly assigned to."""
    return set(event_grants(user))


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
    per_event = event_grants(user)

    # 1. Through the person's own (system) roles: everywhere if the role
    #    covers every event, otherwise on the events they are assigned to.
    if code in codes:
        if event is None or code not in EVENT_SCOPED or all_events:
            return True
        if getattr(event, "pk", event) in per_event:
            return True

    # 2. Through the role they hold on one event. Only event-scoped
    #    permissions travel this way: an event role cannot hand out
    #    organisation-wide powers such as creating users.
    if code not in EVENT_SCOPED:
        return False
    if event is None:
        return any(code in event_codes for event_codes, _scoped in per_event.values())
    event_codes, _scoped = per_event.get(getattr(event, "pk", event), (frozenset(), False))
    return code in event_codes


def cannot_give_system_roles(user, roles, person=None):
    """
    Why `user` may not give these system roles (to `person`), or None if they may.

    The same rule on People, on account creation and on invitations:

    - it takes `roles.manage`, which the events team holds;
    - System Administrator is given and taken away by a superuser only, and
      a System Administrator's roles are changed by a superuser only — so the
      events team can appoint each other and treasurers, but never the
      developer's level of access;
    - nobody changes their own roles (checked by the callers, which know who
      the person is before an account exists).
    """
    from .permissions import SYSTEM_ADMINISTRATOR

    if user.is_superuser:
        return None
    if not has_permission(user, "roles.manage"):
        return "Creating an account is one permission; granting roles is another."
    if any(role.slug == SYSTEM_ADMINISTRATOR for role in roles):
        return "Only the developer (a superuser) can grant System Administrator."
    if person is not None and (
        person.is_superuser
        or person.user_roles.filter(role__slug=SYSTEM_ADMINISTRATOR).exists()
    ):
        return "Only the developer (a superuser) can change a System Administrator's roles."
    return None


def cannot_grant(user, role, event):
    """
    Why `user` may not give `role` to somebody on `event`, or None if they may.

    It must be an *event* role: a system role such as Overall Treasurer is
    granted on People, never slipped in through an event.

    Then, whoever gives people their duties (`roles.manage`: the events team)
    may give any event role, the Event Treasurer included — appointing the
    treasurer is their job. Anybody else hands out no more than they hold on
    that event: an organiser cannot make somebody treasurer.
    """
    from .models import Role

    if role is None or role.kind != Role.EVENT:
        return "That is not an event role."
    if has_permission(user, "roles.manage"):
        return None
    missing = sorted(
        p.code for p in role.permissions.all() if not has_permission(user, p.code, event=event)
    )
    if missing:
        return (
            f"{role.name} includes {', '.join(missing)}, which you do not hold on "
            "this event, so you cannot give it to somebody else."
        )
    return None


def region_limit(user, event):
    """
    The region this user is confined to on `event`, or None for no limit.

    Confined when the role they hold on the event is region-scoped (a
    Ministry Organiser) and nothing else they hold lets them see the whole
    event. A person with no region on file is confined to nothing at all —
    returned as 0, which matches no region — rather than let loose on the
    national list because a field was left empty.
    """
    if user is None or not getattr(user, "is_authenticated", False):
        return 0
    if user.is_superuser:
        return None

    codes, all_events = grants(user)
    event_id = getattr(event, "pk", event)
    per_event = event_grants(user)

    # Their own roles already open the whole event: no limit.
    if "registrations.view" in codes and (all_events or event_id in per_event):
        return None

    _codes, scoped = per_event.get(event_id, (frozenset(), False))
    if not scoped:
        return None
    return user.region_id or 0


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
    if "events.view" in codes and all_events:
        return queryset

    per_event = event_grants(user)
    visible = [
        event_id
        for event_id, (event_codes, _scoped) in per_event.items()
        if "events.view" in codes or "events.view" in event_codes
    ]
    return queryset.filter(pk__in=visible)


def permission_map(user, event=None):
    """
    Every catalogue code with a true/false answer, for the frontend.

    Sent once at sign-in so React can hide what the user cannot use. It is a
    convenience for the interface and carries no authority — every endpoint
    re-checks.
    """
    from .permissions import CODES

    return {code: has_permission(user, code, event) for code in CODES}
