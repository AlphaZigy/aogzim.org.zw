"""
Inviting staff, and accepting an invitation.

Only staff are ever invited — members have no account. What matters here:
the inviter cannot grant more than they may, the link works once and only
while it is fresh, a resend kills the old link, and nothing is granted until
the person accepts with a password of their own.
"""

import datetime
import re
from io import StringIO

from django.core import mail
from django.core.management import call_command
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.access import has_permission, region_limit
from accounts.models import AccessToken, Invitation, Role, User, UserRole
from audit.models import AuditLog
from common.factories import priced_event
from common.testing import ApiTestCase
from events.models import EventUserAssignment
from org.models import Ministry, Region


@override_settings(PORTAL_URL="https://events.example.org")
class InvitationCase(ApiTestCase):
    def setUp(self):
        super().setUp()
        call_command("seed_rbac", stdout=StringIO())
        self.event, _ = priced_event(code="NYC26", name="NYC 2026")
        self.masvingo = Region.objects.create(name="Masvingo")
        self.youth = Ministry.objects.create(name="Youth")

        self.team = User.objects.create_user(
            email="team@example.com", password="pw", full_name="Events Team"
        )
        UserRole.objects.create(user=self.team, role=Role.objects.get(slug="events-team"))
        self.sign_in(self.team)
        self.url = reverse("accounts:invitations")

    def sign_in(self, user):
        _token, plain = AccessToken.objects.issue(user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {plain}")

    def invite(self, **overrides):
        body = {
            "email": "Tendai@Example.com",
            "full_name": "Tendai  Moyo",
            "region": self.masvingo.pk,
            "ministry": self.youth.pk,
            "event": self.event.pk,
            "event_role": "ministry-organiser",
            **overrides,
        }
        return self.client.post(self.url, body, format="json")

    def token_from_mail(self):
        match = re.search(r"/join/([\w\-]+)", mail.outbox[-1].body)
        return match.group(1)


class SendingTests(InvitationCase):
    def test_the_events_team_can_invite_a_ministry_organiser(self):
        response = self.invite()

        self.assertEqual(response.status_code, 201, response.data)
        self.assertTrue(response.data["sent"])
        self.assertEqual(response.data["email"], "tendai@example.com")
        self.assertEqual(response.data["full_name"], "Tendai Moyo")
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("https://events.example.org/join/", mail.outbox[0].body)
        self.assertIn("Organiser — own region on NYC 2026", mail.outbox[0].body)

    def test_the_raw_token_is_never_stored(self):
        self.invite()
        token = self.token_from_mail()
        self.assertFalse(Invitation.objects.filter(token_hash=token).exists())

    def test_an_invitation_must_grant_something(self):
        response = self.invite(event_role="", event=None)
        self.assertEqual(response.status_code, 400)
        self.assertIn("Choose what they will do", response.data["detail"])

    def test_a_ministry_organiser_needs_a_region(self):
        response = self.invite(region=None)
        self.assertEqual(response.status_code, 400)
        self.assertIn("region", response.data["detail"])

    def test_the_events_team_can_invite_the_overall_treasurer(self):
        response = self.invite(event_role="", event=None, system_roles=["finance-officer"])
        self.assertEqual(response.status_code, 201, response.data)

    def test_the_events_team_cannot_invite_a_system_administrator(self):
        response = self.invite(event_role="", event=None, system_roles=["super-administrator"])
        self.assertEqual(response.status_code, 400)
        self.assertIn("superuser", response.data["detail"])

    def test_the_events_team_can_invite_a_treasurer_for_one_event(self):
        response = self.invite(event_role="event-treasurer", region=None)
        self.assertEqual(response.status_code, 201, response.data)

    def test_only_a_superuser_grants_system_administrator(self):
        # Holding the System Administrator role without being a Django
        # superuser is not enough to hand it on.
        admin = User.objects.create_user(
            email="admin@example.com", password="pw", full_name="Admin"
        )
        UserRole.objects.create(user=admin, role=Role.objects.get(slug="super-administrator"))
        self.sign_in(admin)

        response = self.invite(event_role="", event=None, system_roles=["super-administrator"])

        self.assertEqual(response.status_code, 400)
        self.assertIn("superuser", response.data["detail"])

    def test_no_second_invitation_while_one_is_open(self):
        self.invite()
        response = self.invite()
        self.assertEqual(response.status_code, 400)
        self.assertIn("Resend", str(response.data["email"]))

    def test_existing_accounts_are_not_invited(self):
        response = self.invite(email="team@example.com")
        self.assertEqual(response.status_code, 400)

    def test_an_organiser_cannot_invite_anyone(self):
        desk = User.objects.create_user(email="desk@example.com", password="pw", full_name="Desk")
        EventUserAssignment.objects.create(
            event=self.event, user=desk, role=Role.objects.get(slug="event-administrator")
        )
        self.sign_in(desk)
        self.assertEqual(self.invite().status_code, 403)

    def test_it_is_audited(self):
        self.invite()
        entry = AuditLog.objects.filter(action="users.create").first()
        self.assertIn("invited Tendai Moyo", entry.summary)

    def test_a_mail_failure_is_recorded_not_raised(self):
        with override_settings(EMAIL_BACKEND="accounts.tests.BrokenEmailBackend"):
            response = self.invite()
        self.assertEqual(response.status_code, 201)
        self.assertFalse(response.data["sent"])
        self.assertTrue(response.data["send_error"])


class AcceptingTests(InvitationCase):
    def setUp(self):
        super().setUp()
        self.invite()
        self.token = self.token_from_mail()
        self.client.credentials()  # the person accepting is not signed in
        self.accept_url = reverse("accounts:accept-invitation", kwargs={"token": self.token})

    def accept(self, password="a long church password", **extra):
        return self.client.post(self.accept_url, {"password": password, **extra}, format="json")

    def test_the_link_shows_who_it_is_for(self):
        response = self.client.get(self.accept_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["email"], "tendai@example.com")
        self.assertEqual(response.data["event_role"], "Organiser — own region")
        self.assertEqual(response.data["region"], "Masvingo")

    def test_accepting_creates_the_account_with_what_was_decided(self):
        response = self.accept()

        self.assertEqual(response.status_code, 201, response.data)
        user = User.objects.get(email="tendai@example.com")
        self.assertTrue(user.check_password("a long church password"))
        self.assertEqual(user.region, self.masvingo)
        self.assertEqual(user.ministry, self.youth)
        self.assertTrue(has_permission(user, "registrations.create", self.event))
        self.assertEqual(region_limit(user, self.event), self.masvingo.pk)

    def test_the_link_works_once(self):
        self.accept()
        self.assertEqual(self.accept().status_code, 404)
        self.assertEqual(self.client.get(self.accept_url).status_code, 404)

    def test_a_weak_password_is_refused(self):
        response = self.accept(password="123")
        self.assertEqual(response.status_code, 400)
        self.assertIn("password", response.data)
        self.assertFalse(User.objects.filter(email="tendai@example.com").exists())

    def test_an_expired_link_is_refused(self):
        Invitation.objects.update(expires_at=timezone.now() - datetime.timedelta(minutes=1))
        self.assertEqual(self.accept().status_code, 404)

    def test_a_withdrawn_invitation_is_refused(self):
        self.sign_in(self.team)
        invitation = Invitation.objects.get()
        self.client.delete(reverse("accounts:invitation", kwargs={"pk": invitation.pk}))
        self.client.credentials()
        self.assertEqual(self.accept().status_code, 404)

    def test_a_resend_kills_the_old_link(self):
        self.sign_in(self.team)
        invitation = Invitation.objects.get()
        self.client.post(reverse("accounts:invitation", kwargs={"pk": invitation.pk}))
        self.client.credentials()

        self.assertEqual(self.accept().status_code, 404)
        new_url = reverse("accounts:accept-invitation", kwargs={"token": self.token_from_mail()})
        response = self.client.post(new_url, {"password": "a long church password"}, format="json")
        self.assertEqual(response.status_code, 201)

    def test_an_invented_token_is_refused(self):
        url = reverse("accounts:accept-invitation", kwargs={"token": "not-a-real-token"})
        self.assertEqual(self.client.get(url).status_code, 404)
