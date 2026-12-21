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
    ("payments.record_cash", "Record cash payments", FINANCE, True),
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
    ("roles.manage", "Manage roles and permissions", ADMIN, False),
    ("audit.view", "View the audit log", ADMIN, False),
    ("org.manage", "Manage ministries, regions and assemblies", ADMIN, False),
]

CODES = [code for code, _label, _group, _scoped in CATALOGUE]
EVENT_SCOPED = {code for code, _label, _group, scoped in CATALOGUE if scoped}


# Read-only view of one event: the floor every event role stands on.
_SEE_EVENT = ["events.view", "registrations.view"]

# Running the event day to day: stores, equipment, meals, programme, tasks.
_OPERATIONS = [
    "logistics.view", "logistics.manage",
    "programme.view", "programme.manage", "tasks.manage",
]

# Everything about an event's books, for the treasurers.
_BOOKS = ["finance.view", "finance.record", "finance.budget", "finance.approve", "finance.pay"]

# The standard roles, so a new installation is usable before anyone has
# configured anything. Slugs are kept from the first release so existing grants
# carry over; the names follow the church's own words.
#
# `kind` decides where a role is offered. A system role is granted to a person
# on People and applies across the organisation. An event role is granted on an
# event's Team tab and applies to that event only.
#
# `all_events` exempts a system role from per-event assignment.
# `region_scoped` limits an event role to the holder's own region.
DEFAULT_ROLES = [
    # --- system roles ------------------------------------------------------
    {
        "slug": "super-administrator",
        "name": "System Administrator",
        "description": "Full system access: people, roles, settings and every event.",
        "kind": "system",
        "all_events": True,
        "permissions": CODES,
    },
    {
        "slug": "events-team",
        "name": "National Events Team",
        "description": (
            "Runs the church's events: creates and configures them, staffs them "
            "and invites organisers. Sees every event. Not the money totals, "
            "refunds or system settings."
        ),
        "kind": "system",
        "all_events": True,
        "permissions": [
            *_SEE_EVENT,
            "events.create", "events.update", "events.activate",
            "events.manage_registration",
            "registrations.create", "registrations.update", "registrations.cancel",
            "payments.view", "payments.record_cash",
            "pricing.view", "pricing.manage",
            "fields.view", "fields.manage",
            "reports.view", "reports.export",
            "checkin.scan", "checkin.view",
            "finance.view", "finance.record", "finance.budget",
            *_OPERATIONS,
            "users.view", "users.create",
        ],
    },
    {
        "slug": "finance-officer",
        "name": "Overall Treasurer",
        "description": (
            "The church's treasurer: payments and revenue across every event, "
            "reconciliation, refunds and financial reports. Not event setup."
        ),
        "kind": "system",
        "all_events": True,
        "permissions": [
            *_SEE_EVENT,
            "payments.view", "payments.verify", "payments.refund",
            "reports.view", "reports.financial", "reports.export",
            *_BOOKS,
            "logistics.view",
        ],
    },
    # --- event roles -------------------------------------------------------
    {
        "slug": "event-administrator",
        "name": "Event Coordinator",
        "description": (
            "Leads one event: its settings, categories, pricing, form and team, "
            "and everything the desk does."
        ),
        "kind": "event",
        "all_events": False,
        "permissions": [
            *_SEE_EVENT,
            "events.update", "events.activate", "events.manage_registration",
            "registrations.create", "registrations.update", "registrations.cancel",
            "payments.view", "payments.record_cash",
            "pricing.view", "pricing.manage",
            "fields.view", "fields.manage",
            "reports.view", "reports.export",
            "checkin.scan", "checkin.view",
            "finance.view", "finance.record", "finance.budget",
            *_OPERATIONS,
        ],
    },
    {
        "slug": "logistics",
        "name": "Logistics",
        "description": (
            "Runs the storeroom, the kitchen's stock and meals, and the "
            "equipment — sound, tents, chairs, power. Proposes what needs "
            "buying; does not approve or pay."
        ),
        "kind": "event",
        "all_events": False,
        "permissions": [
            *_SEE_EVENT,
            "logistics.view", "logistics.manage",
            "programme.view",
            "finance.view", "finance.budget",
        ],
    },
    {
        "slug": "secretary",
        "name": "Secretary / Programme",
        "description": (
            "Plans the programme, keeps the minutes and follows up the team's "
            "tasks."
        ),
        "kind": "event",
        "all_events": False,
        "permissions": [
            *_SEE_EVENT,
            "programme.view", "programme.manage", "tasks.manage",
            "logistics.view",
        ],
    },
    {
        "slug": "ministry-organiser",
        "name": "Ministry Organiser",
        "description": (
            "A ministry's organiser for their region: registers and follows up "
            "the people from their own region and records their cash. Sees "
            "their region's numbers, not the national list."
        ),
        "kind": "event",
        "region_scoped": True,
        "all_events": False,
        "permissions": [
            *_SEE_EVENT,
            "registrations.create", "registrations.update",
            "payments.record_cash",
            "reports.view",
            "programme.view",
        ],
    },
    {
        "slug": "registration-officer",
        "name": "Registration Desk",
        "description": (
            "Registers attendees, searches registrations, records cash and "
            "checks people in. Deliberately without revenue, pricing or user "
            "management."
        ),
        "kind": "event",
        "all_events": False,
        "permissions": [
            *_SEE_EVENT,
            "registrations.create", "registrations.update",
            "payments.record_cash",
            "checkin.scan",
            "programme.view",
        ],
    },
    {
        "slug": "event-treasurer",
        "name": "Event Treasurer",
        "description": (
            "Looks after one event's money: payments, reconciliation and its "
            "financial report."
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
        "slug": "reporting-officer",
        "name": "Viewer",
        "description": "Sees one event's statistics and exports permitted reports. Nothing else.",
        "kind": "event",
        "all_events": False,
        "permissions": [
            *_SEE_EVENT, "reports.view", "reports.export", "checkin.view",
            "logistics.view", "programme.view",
        ],
    },
    {
        "slug": "gate",
        "name": "Gate / Check-in",
        "description": (
            "Scans people in at the gate and finds them by name when a code "
            "will not scan. Sees who is registered and who has arrived; "
            "nothing about money."
        ),
        "kind": "event",
        "all_events": False,
        "permissions": [*_SEE_EVENT, "checkin.scan", "checkin.view", "programme.view"],
    },
]
