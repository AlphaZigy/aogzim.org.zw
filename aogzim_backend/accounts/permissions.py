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
    # --- payments and finance ----------------------------------------------
    ("payments.view", "View payments", FINANCE, True),
    ("payments.record_cash", "Record cash payments", FINANCE, True),
    ("payments.verify", "Verify and reconcile payments", FINANCE, True),
    ("payments.refund", "Refund payments", FINANCE, True),
    ("reports.view", "View reports and statistics", FINANCE, True),
    ("reports.financial", "View financial reports and revenue", FINANCE, True),
    ("reports.export", "Export reports", FINANCE, True),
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
]

CODES = [code for code, _label, _group, _scoped in CATALOGUE]
EVENT_SCOPED = {code for code, _label, _group, scoped in CATALOGUE if scoped}


# The five roles the specification names, so a new installation is usable
# before anyone has configured anything. `all_events` is the exemption from
# per-event assignment: a Super Administrator is not assigned to events one by
# one, an Event Administrator is.
DEFAULT_ROLES = [
    {
        "slug": "super-administrator",
        "name": "Super Administrator",
        "description": "Full system access.",
        "all_events": True,
        "permissions": CODES,
    },
    {
        "slug": "event-administrator",
        "name": "Event Administrator",
        "description": (
            "Manages assigned events, their categories, pricing and form fields, "
            "and sees their registrations and statistics."
        ),
        "all_events": False,
        "permissions": [
            "events.view", "events.update", "events.activate",
            "events.manage_registration",
            "registrations.view", "registrations.create", "registrations.update",
            "registrations.cancel",
            "pricing.view", "pricing.manage",
            "fields.view", "fields.manage",
            "reports.view", "reports.export",
        ],
    },
    {
        "slug": "registration-officer",
        "name": "Registration Officer",
        "description": (
            "Registers attendees, searches registrations and records cash. "
            "Deliberately without revenue, pricing or user management."
        ),
        "all_events": False,
        "permissions": [
            "events.view",
            "registrations.view", "registrations.create", "registrations.update",
            "payments.record_cash",
        ],
    },
    {
        "slug": "finance-officer",
        "name": "Finance Officer",
        "description": (
            "Sees payments and revenue, reconciles and produces financial "
            "reports. Not event creation or configuration."
        ),
        "all_events": True,
        "permissions": [
            "events.view",
            "registrations.view",
            "payments.view", "payments.verify", "payments.refund",
            "reports.view", "reports.financial", "reports.export",
        ],
    },
    {
        "slug": "reporting-officer",
        "name": "Reporting Officer",
        "description": "Views statistics and exports permitted reports. Nothing else.",
        "all_events": False,
        "permissions": ["events.view", "registrations.view", "reports.view", "reports.export"],
    },
]
