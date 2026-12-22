"""
The permission catalogue.

Permissions are data, not code: they live in a table so roles can be composed
in the admin without a deploy. This module is the source of truth for what
that table should contain — `python manage.py seed_rbac` writes it in, and
re-running it is safe.

The codes are the ones in the specification, section 4.3. Add to this list
rather than inventing codes at the call site, so that every capability the
system enforces is visible in one place and can be granted deliberately.
"""

EVENTS = "Events & Registration"
FINANCE = "Payments & Finance"
OPERATIONS = "Logistics & Programme"
ADMIN = "Admin & Configuration"

# (code, label, group, event_scoped)
#
# `event_scoped` is the half of "Access = Role Permission AND Event Assignment"
# that lives on the permission. A permission marked event-scoped is only
# effective for events the user has been assigned to — unless their role says
# it covers all events. Configuration that is not about one event in
# particular (managing users, defining roles) is not event-scoped, because
# there is no event to assign.
CATALOGUE = [
    # --- events and registration -------------------------------------------
    ("events.view", "View events", EVENTS, True),
    ("events.create", "Create events", EVENTS, False),
    ("events.update", "Edit events", EVENTS, True),
    ("events.delete", "Delete events", EVENTS, True),
    ("events.activate", "Activate and archive events", EVENTS, True),
    ("events.manage_registration", "Open and close registration", EVENTS, True),
    ("registrations.view", "View registrations", EVENTS, True),
    ("registrations.create", "Register attendees", EVENTS, True),
    ("registrations.update", "Edit registrations", EVENTS, True),
    ("registrations.cancel", "Cancel registrations", EVENTS, True),
    ("checkin.scan", "Check people in at the gate", EVENTS, True),
    ("checkin.view", "See attendance", EVENTS, True),
    # --- payments and finance ----------------------------------------------
    ("payments.view", "View payments", FINANCE, True),
    ("payments.record_cash", "Record cash and EcoCash payments", FINANCE, True),
    ("payments.verify", "Verify and reconcile payments", FINANCE, True),
    ("payments.refund", "Refund payments", FINANCE, True),
    ("reports.view", "View reports and statistics", FINANCE, True),
    ("reports.financial", "View financial reports and revenue", FINANCE, True),
    ("reports.export", "Export reports", FINANCE, True),
    # The event's own books: service collections, donations, the budget and
    # what has been paid against it. Recording, approving and paying are
    # separate so one person cannot both ask for money and release it.
    ("finance.view", "See an event's collections, donations and budget", FINANCE, True),
    ("finance.record", "Record collections and donations", FINANCE, True),
    ("finance.budget", "Plan budget lines", FINANCE, True),
    ("finance.approve", "Approve budget lines and verify collections", FINANCE, True),
    ("finance.pay", "Record payments to suppliers", FINANCE, True),
    # Closing is final: only the system administrator can reopen.
    ("finance.close", "Close an event's books", FINANCE, True),
    # --- running the event ------------------------------------------------
    ("logistics.view", "See the storeroom, equipment and meals", OPERATIONS, True),
    ("logistics.manage", "Run the storeroom, equipment and meals", OPERATIONS, True),
    ("programme.view", "See the programme, tasks and minutes", OPERATIONS, True),
    ("programme.manage", "Plan the programme and keep minutes", OPERATIONS, True),
    ("tasks.manage", "Assign and track the team's tasks", OPERATIONS, True),
    # --- administration and configuration ----------------------------------
    ("users.view", "View users", ADMIN, False),
    ("users.create", "Create users", ADMIN, False),
    ("users.update", "Edit users", ADMIN, False),
    ("users.disable", "Disable users", ADMIN, False),
    ("pricing.view", "View pricing", ADMIN, True),
    ("pricing.manage", "Manage pricing periods and prices", ADMIN, True),
    ("fields.view", "View registration form fields", ADMIN, True),
    ("fields.manage", "Manage registration form fields", ADMIN, True),
    # Giving people roles: the events team appoints organisers, gate helpers
    # and treasurers. Never the System Administrator role, which only a
    # superuser grants, and never one's own roles (see accounts/admin_api.py).
    ("roles.manage", "Give people their roles and duties", ADMIN, False),
    ("audit.view", "View the audit log", ADMIN, False),
    ("org.manage", "Manage ministries, regions and assemblies", ADMIN, False),
    # The church's contacts: suppliers, venues, speakers, transport.
    ("directory.view", "See the contacts directory", ADMIN, False),
    ("directory.manage", "Keep the contacts directory", ADMIN, False),
]

CODES = [code for code, _label, _group, _scoped in CATALOGUE]
EVENT_SCOPED = {code for code, _label, _group, scoped in CATALOGUE if scoped}

# The one role only a superuser can give or take away.
SYSTEM_ADMINISTRATOR = "super-administrator"


# Read-only view of one event: the floor every event role stands on.
_SEE_EVENT = ["events.view", "registrations.view"]

# Running the event day to day: stores, equipment, meals, programme, tasks.
_OPERATIONS = [
    "logistics.view", "logistics.manage",
    "programme.view", "programme.manage", "tasks.manage",
]

# Everything about an event's books, for the treasurers.
_BOOKS = [
    "finance.view", "finance.record", "finance.budget", "finance.approve", "finance.pay",
    "finance.close",
]

# What an organiser does for the people they look after: register them,
# correct their details (every correction is recorded), take their cash,
# download the lists, and help at the gate.
_ORGANISER = [
    *_SEE_EVENT,
    "registrations.create", "registrations.update",
    "payments.view", "payments.record_cash",
    "reports.view", "reports.export",
    "checkin.scan", "checkin.view",
    "programme.view",
]

# Three tiers, and two duties that carry rights of their own.
#
#   System Administrator   the developer: everything, including the console.
#   Events Team            run every event and appoint everybody else.
#   Organiser              their own region's people on one event — or the
#                          whole event, when the events team decides so.
#
#   Treasurer              the only duty with rights the events team does not
#                          have: verifying money and approving and paying
#                          spending. Overall (every event) or for one event.
#   Gate helper            ushers: scan people in, nothing else.
#
# Other duties — secretary, logistics, programme — are things events team
# members do, not separate access: the events team already has those rights.
#
# `kind` decides where a role is offered. A system role is granted to a person
# on People and applies across the organisation. An event role is granted on an
# event's Team tab and applies to that event only. `all_events` exempts a
# system role from per-event assignment. `region_scoped` limits an event role
# to the holder's own region. Slugs are kept from the first release so
# existing grants carry over.
DEFAULT_ROLES = [
    # --- system roles ------------------------------------------------------
    {
        "slug": SYSTEM_ADMINISTRATOR,
        "name": "System Administrator",
        "description": (
            "The developer. Everything, including the system console at /admin, "
            "where every change is recorded with a reason."
        ),
        "kind": "system",
        "all_events": True,
        "permissions": CODES,
    },
    {
        "slug": "events-team",
        "name": "Events Team",
        "description": (
            "Runs the church's events: creates, starts, stops and deletes them, "
            "plans them, and appoints organisers, gate helpers and treasurers. "
            "Sees every event and its money, but verifying money and approving "
            "spending is the treasurer's."
        ),
        "kind": "system",
        "all_events": True,
        "permissions": [
            *_SEE_EVENT,
            "events.create", "events.update", "events.delete", "events.activate",
            "events.manage_registration",
            "registrations.create", "registrations.update", "registrations.cancel",
            "payments.view", "payments.record_cash",
            "pricing.view", "pricing.manage",
            "fields.view", "fields.manage",
            "reports.view", "reports.financial", "reports.export",
            "checkin.scan", "checkin.view",
            "finance.view", "finance.record", "finance.budget",
            *_OPERATIONS,
            "users.view", "users.create", "users.update", "users.disable",
            "roles.manage",
            "audit.view",
            "org.manage",
            "directory.view", "directory.manage",
        ],
    },
    {
        "slug": "finance-officer",
        "name": "Overall Treasurer",
        "description": (
            "The church's treasurer, across every event: verifies payments and "
            "collections, approves and pays spending, refunds, and the financial "
            "reports."
        ),
        "kind": "system",
        "all_events": True,
        "permissions": [
            *_SEE_EVENT,
            "payments.view", "payments.verify", "payments.refund",
            "reports.view", "reports.financial", "reports.export",
            *_BOOKS,
            "logistics.view",
            "audit.view",
            "directory.view",
        ],
    },
    # --- event roles -------------------------------------------------------
    {
        "slug": "ministry-organiser",
        "name": "Organiser — own region",
        "description": (
            "Registers their own region's people for this event, corrects their "
            "details, takes their cash and downloads their lists. Sees only their "
            "region."
        ),
        "kind": "event",
        "region_scoped": True,
        "all_events": False,
        "permissions": _ORGANISER,
    },
    {
        "slug": "event-administrator",
        "name": "Organiser — whole event",
        "description": (
            "The same as an organiser, for every region's people on this event. "
            "For organisers the events team has given more."
        ),
        "kind": "event",
        "all_events": False,
        "permissions": _ORGANISER,
    },
    {
        "slug": "event-treasurer",
        "name": "Event Treasurer",
        "description": (
            "Looks after this event's money: verifies payments and collections, "
            "approves and pays spending, and the financial report."
        ),
        "kind": "event",
        "all_events": False,
        "permissions": [
            *_SEE_EVENT,
            "payments.view", "payments.record_cash", "payments.verify",
            "reports.view", "reports.financial", "reports.export",
            *_BOOKS,
            "logistics.view", "programme.view",
        ],
    },
    {
        "slug": "gate",
        "name": "Gate helper",
        "description": (
            "An usher: scans people in at the gate and finds them by name when a "
            "code will not scan. Nothing about money."
        ),
        "kind": "event",
        "all_events": False,
        "permissions": [*_SEE_EVENT, "checkin.scan", "checkin.view"],
    },
]

# Roles from the first release that the three tiers replace. `seed_rbac` moves
# anyone holding one to its replacement, says so, and removes the old role.
# Their work belongs to the events team now; the events team can re-appoint.
RETIRED_ROLES = {
    "logistics": "event-administrator",
    "secretary": "event-administrator",
    "registration-officer": "event-administrator",
    "reporting-officer": "event-administrator",
}
