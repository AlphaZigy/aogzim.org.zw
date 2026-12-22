from io import StringIO

from django.core.management import call_command
from django.urls import reverse

from accounts.access import forget
from accounts.models import AccessToken, Role, User, UserRole
from audit.models import AuditLog
from common.testing import ApiTestCase
from directory.models import Entry


class DirectoryTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        call_command("seed_rbac", stdout=StringIO())
        self.team = self.person("team@example.com", "events-team")
        self.treasurer = self.person("t@example.com", "finance-officer")
        self.nobody = self.person("n@example.com", None)

    def person(self, email, role):
        user = User.objects.create_user(email=email, password="pw", full_name=email.split("@")[0])
        if role:
            UserRole.objects.create(user=user, role=Role.objects.get(slug=role))
        forget(user)
        return user

    def as_(self, user):
        _token, plain = AccessToken.objects.issue(user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {plain}")

    def test_the_team_keeps_it_the_treasurer_reads_it(self):
        url = reverse("directory:entries")
        self.as_(self.team)
        response = self.client.post(url, {"name": "Zupco Buses", "kind": "transport",
                                          "phone": "0772111222", "services": "65-seater buses"},
                                    format="json")
        self.assertEqual(response.status_code, 201)
        self.assertTrue(AuditLog.objects.filter(action="directory.add").exists())

        self.as_(self.treasurer)
        self.assertEqual(self.client.get(url, {"q": "bus"}).json()["results"][0]["name"], "Zupco Buses")
        self.assertEqual(self.client.post(url, {"name": "X", "phone": "1"}, format="json").status_code, 403)

        self.as_(self.nobody)
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_an_entry_needs_a_way_to_reach_them_and_is_archived_not_deleted(self):
        url = reverse("directory:entries")
        self.as_(self.team)
        self.assertEqual(self.client.post(url, {"name": "Nobody"}, format="json").status_code, 400)
        entry = Entry.objects.create(name="Old caterer", phone="0771", kind="caterer")
        response = self.client.patch(reverse("directory:entry", kwargs={"pk": entry.pk}),
                                     {"is_active": False}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get(url).json()["results"], [])
        self.assertEqual(len(self.client.get(url, {"archived": "1"}).json()["results"]), 1)
        self.assertTrue(AuditLog.objects.filter(action="directory.archive").exists())
