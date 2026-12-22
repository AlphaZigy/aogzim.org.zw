"""
Writes the permission catalogue and the standard roles into the database.

    python manage.py seed_rbac

Run it after every deploy that adds a permission. It is idempotent: existing
rows are updated, nothing is duplicated, and roles someone created by hand are
left alone.

Two behaviours are worth knowing before running it on a live system.

Permissions no longer in the catalogue are **reported, not deleted**. Deleting
one would silently strip it from every role that holds it, and a permission
that disappeared because of a typo in the catalogue should be a message on the
console, not a quiet loss of access. `--prune` removes them when that really is
what you want.

The standard roles (marked `is_system`) have their permissions **reset** to
the catalogue's definition on every run. That is what makes the seed
authoritative, and it is why the help text on `Role.is_system` says to copy a
system role rather than edit it.

Standard roles that have been retired (`RETIRED_ROLES`) are removed, and
anyone holding one is moved to its replacement first, printed and audited.
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from accounts.access import forget
from accounts.models import Invitation, Permission, Role, User, UserRole
from accounts.permissions import CATALOGUE, DEFAULT_ROLES, RETIRED_ROLES
from common.console import use_utf8


class Command(BaseCommand):
    help = "Create or update the RBAC permissions and the standard roles"

    def add_arguments(self, parser):
        parser.add_argument(
            "--prune",
            action="store_true",
            help="Delete permissions that are no longer in the catalogue.",
        )
        parser.add_argument(
            "--grant-superusers",
            action="store_true",
            help="Also give every superuser the Super Administrator role.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        use_utf8(self.stdout, self.stderr)

        created, updated = self.sync_permissions()
        self.stdout.write(f"Permissions: {created} added, {updated} updated.")

        self.report_or_prune(options["prune"])
        self.sync_roles()
        self.retire_roles()

        if options["grant_superusers"]:
            self.grant_superusers()

        # Grants are cached for a minute; without this, the first requests
        # after a deploy would be answered from the old configuration.
        for user in User.objects.all():
            forget(user)

        self.stdout.write(self.style.SUCCESS("\nRBAC is up to date."))

    # ------------------------------------------------------------------

    def sync_permissions(self):
        created = updated = 0
        for code, label, group, event_scoped in CATALOGUE:
            _, was_created = Permission.objects.update_or_create(
                code=code,
                defaults={"label": label, "group": group, "event_scoped": event_scoped},
            )
            created += was_created
            updated += not was_created
        return created, updated

    def report_or_prune(self, prune):
        known = {code for code, _l, _g, _s in CATALOGUE}
        stale = Permission.objects.exclude(code__in=known)
        if not stale.exists():
            return

        codes = ", ".join(stale.values_list("code", flat=True))
        if prune:
            count = stale.count()
            stale.delete()
            self.stdout.write(self.style.WARNING(f"Removed {count} stale: {codes}"))
        else:
            self.stdout.write(
                self.style.WARNING(
                    f"\nIn the database but not in the catalogue: {codes}\n"
                    "  Left in place. Any role holding one still holds it. Run with\n"
                    "  --prune to delete them, once you are sure they are not a typo."
                )
            )

    def sync_roles(self):
        for spec in DEFAULT_ROLES:
            role, created = Role.objects.update_or_create(
                slug=spec["slug"],
                defaults={
                    "name": spec["name"],
                    "description": spec["description"],
                    "all_events": spec["all_events"],
                    "kind": spec.get("kind", Role.SYSTEM),
                    "region_scoped": spec.get("region_scoped", False),
                    "is_system": True,
                },
            )
            permissions = Permission.objects.filter(code__in=spec["permissions"])
            role.permissions.set(permissions)

            word = "created" if created else "updated"
            scope = "all events" if spec["all_events"] else "assigned events"
            self.stdout.write(f"  {role.name}: {word}, {permissions.count()} permissions, {scope}")

    def retire_roles(self):
        """
        Moves everyone off a standard role that no longer exists, then removes it.

        Only roles the seed created (`is_system`); a role somebody made by hand
        with the same slug is left alone. Each move is printed and audited, so
        the events team can see who to re-appoint.
        """
        from audit.record import record
        from events.models import EventUserAssignment

        for old_slug, new_slug in RETIRED_ROLES.items():
            old = Role.objects.filter(slug=old_slug, is_system=True).first()
            if old is None:
                continue
            new = Role.objects.get(slug=new_slug)

            moved = []
            for assignment in EventUserAssignment.objects.filter(role=old).select_related("user", "event"):
                assignment.role = new
                assignment.save(update_fields=["role"])
                moved.append(f"{assignment.user.get_full_name()} on {assignment.event}")
            for user_role in UserRole.objects.filter(role=old).select_related("user"):
                if UserRole.objects.filter(user=user_role.user, role=new).exists():
                    user_role.delete()
                else:
                    user_role.role = new
                    user_role.save(update_fields=["role"])
                moved.append(user_role.user.get_full_name())
            for invitation in Invitation.objects.filter(event_role=old):
                invitation.event_role = new
                invitation.save(update_fields=["event_role"])
            for invitation in Invitation.objects.filter(system_roles=old):
                invitation.system_roles.remove(old)

            old_name = old.name
            old.delete()
            summary = f"Retired the role {old_name}; holders moved to {new.name}"
            if moved:
                summary += f": {', '.join(moved)}"
            record("roles.retire", summary[:300], changes={"moved": moved, "from": old_slug, "to": new_slug})
            self.stdout.write(self.style.WARNING(f"  {summary}."))

    def grant_superusers(self):
        """
        Convenience for a fresh install.

        A superuser already passes every check, so this changes nothing about
        what they can do. It exists so the portal shows them a role rather
        than an empty list, and so `Login.has_portal_access` is satisfied the
        ordinary way.
        """
        from accounts.models import UserRole

        role = Role.objects.get(slug="super-administrator")
        for user in User.objects.filter(is_superuser=True):
            _, created = UserRole.objects.get_or_create(user=user, role=role)
            if created:
                self.stdout.write(f"  granted Super Administrator to {user.email}")
