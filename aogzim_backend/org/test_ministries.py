"""Ministries are data an administrator manages, never a list in code."""

from io import StringIO

from django.core.management import call_command
from django.urls import reverse

from accounts.models import AccessToken, Role, User, UserRole
from common.testing import ApiTestCase
from org.models import Ministry


class MinistryCase(ApiTestCase):
    def setUp(self):
        super().setUp()
        call_command("seed_rbac", stdout=StringIO())
        self.url = reverse("org:ministry-list")

    def sign_in_as(self, slug):
        user = User.objects.create_user(
            email=f"{slug}@example.com", password="pw", full_name=slug.title()
        )
        UserRole.objects.create(user=user, role=Role.objects.get(slug=slug))
        _token, plain = AccessToken.objects.issue(user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {plain}")
        return user


class SeedTests(MinistryCase):
    def test_it_adds_the_starting_five_once(self):
        call_command("seed_ministries", stdout=StringIO())
        call_command("seed_ministries", stdout=StringIO())
        self.assertEqual(
            sorted(Ministry.objects.values_list("name", flat=True)),
            ["Children's Church", "Girls", "Men", "Mothers", "Youth"],
        )

    def test_it_never_revives_one_an_administrator_retired(self):
        call_command("seed_ministries", stdout=StringIO())
        Ministry.objects.filter(name="Men").update(is_active=False)
        call_command("seed_ministries", stdout=StringIO())
        self.assertFalse(Ministry.objects.get(name="Men").is_active)


class ApiTests(MinistryCase):
    def test_anyone_signed_in_reads_the_active_ones(self):
        Ministry.objects.create(name="Youth")
        Ministry.objects.create(name="Retired", is_active=False)
        self.sign_in_as("finance-officer")

        response = self.client.get(self.url)
        self.assertEqual([row["name"] for row in response.data], ["Youth"])

    def test_signed_out_is_refused(self):
        self.assertEqual(self.client.get(self.url).status_code, 401)

    def test_an_administrator_adds_and_retires_one(self):
        self.sign_in_as("super-administrator")

        created = self.client.post(self.url, {"name": "  Ushers  "}, format="json")
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.data["name"], "Ushers")

        detail = reverse("org:ministry-detail", kwargs={"pk": created.data["id"]})
        retired = self.client.patch(detail, {"is_active": False}, format="json")
        self.assertFalse(retired.data["is_active"])

    def test_names_are_unique_ignoring_case(self):
        Ministry.objects.create(name="Youth")
        self.sign_in_as("super-administrator")
        response = self.client.post(self.url, {"name": "youth"}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_the_events_team_manages_them(self):
        self.sign_in_as("events-team")
        response = self.client.post(self.url, {"name": "Ushers"}, format="json")
        self.assertEqual(response.status_code, 201)

    def test_the_treasurer_cannot_manage_them(self):
        self.sign_in_as("finance-officer")
        response = self.client.post(self.url, {"name": "Ushers"}, format="json")
        self.assertEqual(response.status_code, 403)
