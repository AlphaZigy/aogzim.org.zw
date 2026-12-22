"""
Managing people from inside the portal.

The tests that matter are the ones about privilege: that creating an account
is not the same permission as granting it a role, that nobody can widen their
own access, and that only a superuser can hand out a role covering every event.
"""

from django.urls import reverse

from accounts.access import forget
from accounts.models import AccessToken, Permission, Role, User, UserRole
from audit.models import AuditLog
from common.testing import ApiTestCase
from events.test_api import user_with


def role(slug, name, permissions, all_events=False):
    entry, _ = Role.objects.get_or_create(slug=slug, defaults={"name": name})
    entry.name = name
    entry.all_events = all_events
    entry.save(update_fields=["name", "all_events"])
    entry.permissions.set(
        [
            Permission.objects.get_or_create(code=code, defaults={"label": code})[0]
            for code in permissions
        ]
    )
    return entry


class PeopleCase(ApiTestCase):
    permissions = ["users.view", "users.create", "users.update", "users.disable", "roles.manage"]

    def setUp(self):
        super().setUp()
        self.admin = user_with(self.permissions, all_events=True, email="admin@aogzim.org.zw", slug="admin")
        self.authenticate(self.admin)

        role("registration-officer", "Registration Officer", ["registrations.create"])
        role("super-administrator", "Super Administrator", ["users.view"], all_events=True)

        self.list_url = reverse("accounts:people")

    def authenticate(self, user):
        _token, plain = AccessToken.objects.issue(user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {plain}")


class CreateTests(PeopleCase):
    def test_creating_an_organiser(self):
        response = self.client.post(
            self.list_url,
            {"email": "Rudo@AOGZIM.org.zw", "full_name": "Rudo Chikafu", "phone": "0771234567"},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["email"], "rudo@aogzim.org.zw", "not lower-cased")
        self.assertEqual(response.data["phone"], "+263771234567", "not normalised")

    def test_a_new_account_has_no_usable_password(self):
        """
        A password typed by an administrator is a password two people know,
        and it is almost always the church's name with a number after it.
        """
        self.client.post(
            self.list_url, {"email": "rudo@aogzim.org.zw", "full_name": "Rudo"}, format="json"
        )
        person = User.objects.get(email="rudo@aogzim.org.zw")
        self.assertFalse(person.has_usable_password())

    def test_a_duplicate_address_is_refused(self):
        self.client.post(
            self.list_url, {"email": "rudo@aogzim.org.zw", "full_name": "Rudo"}, format="json"
        )
        response = self.client.post(
            self.list_url, {"email": "rudo@aogzim.org.zw", "full_name": "Someone"}, format="json"
        )
        self.assertEqual(response.status_code, 400)

    def test_creating_is_a_different_permission_from_granting_roles(self):
        creator = user_with(
            ["users.view", "users.create"], all_events=True, email="creator@aogzim.org.zw", slug="creator"
        )
        self.authenticate(creator)

        response = self.client.post(
            self.list_url,
            {"email": "rudo@aogzim.org.zw", "full_name": "Rudo", "roles": ["registration-officer"]},
            format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_creating_is_audited(self):
        self.client.post(
            self.list_url, {"email": "rudo@aogzim.org.zw", "full_name": "Rudo Chikafu"}, format="json"
        )
        entry = AuditLog.objects.filter(action="users.create").first()
        self.assertIn("Rudo Chikafu", entry.summary)

    def test_view_does_not_imply_create(self):
        viewer = user_with(["users.view"], all_events=True, email="viewer@aogzim.org.zw", slug="viewer")
        self.authenticate(viewer)

        self.assertEqual(self.client.get(self.list_url).status_code, 200)
        self.assertEqual(
            self.client.post(
                self.list_url, {"email": "a@aogzim.org.zw", "full_name": "A"}, format="json"
            ).status_code,
            403,
        )

    def test_the_list_is_searchable(self):
        self.client.post(
            self.list_url, {"email": "rudo@aogzim.org.zw", "full_name": "Rudo Chikafu"}, format="json"
        )
        self.assertEqual(len(self.client.get(self.list_url, {"q": "Chikafu"}).data), 1)
        self.assertEqual(len(self.client.get(self.list_url, {"q": "nobody"}).data), 0)


class RoleTests(PeopleCase):
    def setUp(self):
        super().setUp()
        self.person = User.objects.create_user(
            email="rudo@aogzim.org.zw", password="pw", full_name="Rudo Chikafu"
        )
        self.url = reverse("accounts:person-roles", kwargs={"pk": self.person.pk})

    def test_granting_a_role(self):
        response = self.client.put(self.url, {"roles": ["registration-officer"]}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([entry["slug"] for entry in response.data["roles"]], ["registration-officer"])

    def test_the_list_replaces_rather_than_adds(self):
        self.client.put(self.url, {"roles": ["registration-officer"]}, format="json")
        response = self.client.put(self.url, {"roles": []}, format="json")
        self.assertEqual(response.data["roles"], [])

    def test_nobody_can_change_their_own_roles(self):
        """
        The guard that stops an account quietly widening its own access.
        """
        mine = reverse("accounts:person-roles", kwargs={"pk": self.admin.pk})
        response = self.client.put(mine, {"roles": ["super-administrator"]}, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("your own roles", response.data["detail"])

    def test_only_a_superuser_can_grant_system_administrator(self):
        response = self.client.put(self.url, {"roles": ["super-administrator"]}, format="json")
        self.assertEqual(response.status_code, 403)
        self.assertIn("System Administrator", response.data["detail"])

    def test_nobody_but_a_superuser_changes_the_developers_roles(self):
        root = User.objects.create_superuser(email="dev@aogzim.org.zw", password="pw", full_name="Dev")
        url = reverse("accounts:person-roles", kwargs={"pk": root.pk})
        response = self.client.put(url, {"roles": []}, format="json")
        self.assertEqual(response.status_code, 403)

    def test_nobody_but_a_superuser_edits_the_developers_account(self):
        root = User.objects.create_superuser(email="dev@aogzim.org.zw", password="pw", full_name="Dev")
        url = reverse("accounts:person", kwargs={"pk": root.pk})
        response = self.client.patch(url, {"two_factor_enabled": False}, format="json")
        self.assertEqual(response.status_code, 403)
        root.refresh_from_db()
        self.assertTrue(root.two_factor_enabled)

    def test_a_superuser_can(self):
        root = User.objects.create_superuser(
            email="root@aogzim.org.zw", password="pw", full_name="Root"
        )
        self.authenticate(root)

        response = self.client.put(self.url, {"roles": ["super-administrator"]}, format="json")
        self.assertEqual(response.status_code, 200)

    def test_an_unknown_role_is_refused(self):
        response = self.client.put(self.url, {"roles": ["invented"]}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("No such role", str(response.data["roles"]))

    def test_a_revoked_role_takes_effect_at_once(self):
        """
        Grants are cached for a minute; without clearing it a revoked role
        stays in force while the administrator watches.
        """
        from accounts.access import has_permission

        self.client.put(self.url, {"roles": ["registration-officer"]}, format="json")
        self.assertTrue(has_permission(self.person, "registrations.create"))

        self.client.put(self.url, {"roles": []}, format="json")
        self.assertFalse(has_permission(self.person, "registrations.create"))

    def test_granting_needs_roles_manage(self):
        without = user_with(
            ["users.view", "users.update"], all_events=True, email="w@aogzim.org.zw", slug="without"
        )
        self.authenticate(without)
        self.assertEqual(
            self.client.put(self.url, {"roles": ["registration-officer"]}, format="json").status_code,
            403,
        )

    def test_the_change_is_audited_with_before_and_after(self):
        self.client.put(self.url, {"roles": ["registration-officer"]}, format="json")
        entry = AuditLog.objects.filter(action="roles.manage").first()

        self.assertIn("Registration Officer", entry.summary)
        self.assertIn("was none", entry.summary)


class AccessTests(PeopleCase):
    def setUp(self):
        super().setUp()
        self.person = User.objects.create_user(
            email="rudo@aogzim.org.zw", password="pw", full_name="Rudo Chikafu"
        )
        UserRole.objects.create(user=self.person, role=Role.objects.get(slug="registration-officer"))
        forget(self.person)
        self.url = reverse("accounts:person-access", kwargs={"pk": self.person.pk})

    def test_disabling_stops_their_sessions_immediately(self):
        _token, plain = AccessToken.objects.issue(self.person)
        self.client.post(self.url, {"is_active": False}, format="json")

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {plain}")
        self.assertEqual(self.client.get(reverse("accounts:me")).status_code, 401)

    def test_disabling_does_not_delete_them(self):
        """A person who leaves keeps their audit trail."""
        self.client.post(self.url, {"is_active": False}, format="json")
        self.assertTrue(User.objects.filter(pk=self.person.pk).exists())

    def test_re_enabling_works(self):
        self.client.post(self.url, {"is_active": False}, format="json")
        response = self.client.post(self.url, {"is_active": True}, format="json")
        self.assertTrue(response.data["is_active"])

    def test_you_cannot_disable_yourself(self):
        mine = reverse("accounts:person-access", kwargs={"pk": self.admin.pk})
        response = self.client.post(mine, {"is_active": False}, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("your own account", response.data["detail"])

    def test_only_a_superuser_can_disable_a_superuser(self):
        root = User.objects.create_superuser(
            email="root@aogzim.org.zw", password="pw", full_name="Root"
        )
        url = reverse("accounts:person-access", kwargs={"pk": root.pk})
        response = self.client.post(url, {"is_active": False}, format="json")
        self.assertEqual(response.status_code, 403)

    def test_it_is_audited(self):
        self.client.post(self.url, {"is_active": False}, format="json")
        entry = AuditLog.objects.filter(action="users.disable").first()
        self.assertIn("disabled Rudo Chikafu", entry.summary)


class RoleCatalogueTests(PeopleCase):
    def test_it_lists_the_roles_and_explains_the_permissions(self):
        response = self.client.get(reverse("accounts:roles"))

        self.assertEqual(response.status_code, 200)
        slugs = {entry["slug"] for entry in response.data["roles"]}
        self.assertIn("registration-officer", slugs)

        # Each permission comes with a label, so the interface can say what it
        # means rather than showing a bare dotted code.
        codes = {entry["code"] for entry in response.data["permissions"]}
        self.assertIn("payments.record_cash", codes)
        first = response.data["permissions"][0]
        self.assertTrue(first["label"] and first["group"])
