"""
Sign-in and authorisation.

Two areas, and both are here because getting them wrong is expensive rather
than because they are hard: the two-step sign-in, and
`Access = Role Permission AND Event Assignment`.
"""

from datetime import timedelta

from django.conf import settings
from django.core import mail
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIRequestFactory

from accounts.access import forget, has_permission, permission_map, visible_events
from accounts.api import EventPermission, HasPermission
from accounts.models import AccessToken, LoginChallenge, Permission, Role, User, UserRole
from accounts.permissions import CATALOGUE, CODES, DEFAULT_ROLES
from common.testing import ApiTestCase
from events.models import Event, EventUserAssignment


def make_user(email="organiser@aogzim.org.zw", password="correct-horse-battery", **extra):
    extra.setdefault("full_name", "Tendai Moyo")
    return User.objects.create_user(email=email, password=password, **extra)


def give_role(user, slug, permissions, all_events=False):
    role, _ = Role.objects.get_or_create(
        slug=slug, defaults={"name": slug.title(), "all_events": all_events}
    )
    role.all_events = all_events
    role.save(update_fields=["all_events"])
    role.permissions.set(
        [
            Permission.objects.get_or_create(
                code=code, defaults={"label": code, "event_scoped": True}
            )[0]
            for code in permissions
        ]
    )
    UserRole.objects.get_or_create(user=user, role=role)
    forget(user)
    return role


class CatalogueTests(ApiTestCase):
    def test_every_role_grants_only_codes_that_exist(self):
        """
        A typo in DEFAULT_ROLES would silently grant nothing.

        `seed_rbac` looks roles' permissions up by code, so a misspelled entry
        is not an error — it just quietly fails to match, and the role ships
        with one capability fewer than intended.
        """
        known = set(CODES)
        for spec in DEFAULT_ROLES:
            unknown = set(spec["permissions"]) - known
            self.assertEqual(unknown, set(), f"{spec['slug']} grants unknown codes")

    def test_codes_are_unique(self):
        self.assertEqual(len(CODES), len(set(CODES)))

    def test_every_code_is_namespaced(self):
        for code, _label, _group, _scoped in CATALOGUE:
            self.assertIn(".", code, f"{code} has no namespace")


class SignInTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.password = "correct-horse-battery"
        self.user = make_user(password=self.password)
        give_role(self.user, "registration-officer", ["registrations.view"])
        self.login_url = reverse("accounts:login")
        self.verify_url = reverse("accounts:verify-2fa")
        self.resend_url = reverse("accounts:resend-code")

    def login(self, **overrides):
        payload = {"email": self.user.email, "password": self.password}
        payload.update(overrides)
        return self.client.post(self.login_url, payload, format="json")

    def resend(self, challenge):
        return self.client.post(self.resend_url, {"challenge": challenge}, format="json")

    def expire(self, challenge_token):
        """Ages the code out without waiting ten minutes for it."""
        challenge = LoginChallenge.objects.get(challenge=challenge_token)
        challenge.expires_at = timezone.now() - timedelta(seconds=1)
        challenge.save(update_fields=["expires_at"])
        return challenge

    def test_step_one_returns_a_challenge_and_never_a_token(self):
        response = self.login()
        self.assertEqual(response.status_code, 200)
        self.assertIn("challenge", response.data)
        self.assertNotIn("token", response.data)

    def test_step_one_emails_a_six_digit_code(self):
        self.login()
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, [self.user.email])

        challenge = LoginChallenge.objects.get()
        code = self.code_from(message)
        self.assertTrue(challenge.verify(code))

    def test_the_code_is_not_in_the_response(self):
        """The code must travel by email, or the second factor is not one."""
        response = self.login()
        body = str(response.data)
        code = self.code_from(mail.outbox[0])
        self.assertNotIn(code, body)

    def test_full_round_trip_issues_a_working_token(self):
        challenge = self.login().data["challenge"]
        code = self.code_from(mail.outbox[0])

        response = self.client.post(
            self.verify_url, {"challenge": challenge, "code": code}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        token = response.data["token"]

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        me = self.client.get(reverse("accounts:me"))
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.data["email"], self.user.email)

    def test_signing_in_records_when(self):
        """
        Otherwise the People screen says somebody who signs in daily has
        never signed in, which is worse than showing nothing.
        """
        self.assertIsNone(self.user.last_login)

        challenge = self.login().data["challenge"]
        code = self.code_from(mail.outbox[0])
        self.client.post(self.verify_url, {"challenge": challenge, "code": code}, format="json")

        self.user.refresh_from_db()
        self.assertIsNotNone(self.user.last_login)

    def test_wrong_password_and_unknown_address_answer_identically(self):
        """
        Otherwise the login form becomes a directory of church addresses.
        """
        wrong = self.login(password="not-it")
        unknown = self.login(email="nobody@aogzim.org.zw", password="anything")

        self.assertEqual(wrong.status_code, unknown.status_code)
        self.assertEqual(wrong.data["detail"], unknown.data["detail"])
        self.assertEqual(len(mail.outbox), 0)

    def test_disabled_account_cannot_sign_in(self):
        self.user.is_active = False
        self.user.save(update_fields=["is_active"])
        self.assertEqual(self.login().status_code, 400)

    def test_a_superuser_with_no_role_still_signs_in(self):
        """
        The portal is the administration portal as well as the organiser one.

        A superuser created by `createsuperuser` holds no Role row until
        `seed_rbac --grant-superusers` runs, and they must not be locked out of
        the system in the meantime — they are the account that fixes a broken
        role configuration.
        """
        root = User.objects.create_superuser(
            email="root@aogzim.org.zw", password=self.password, full_name="Root"
        )
        self.assertFalse(root.user_roles.exists())

        response = self.login(email=root.email)
        self.assertEqual(response.status_code, 200)

        challenge = response.data["challenge"]
        code = self.code_from(mail.outbox[0])
        session = self.client.post(
            self.verify_url, {"challenge": challenge, "code": code}, format="json"
        )
        self.assertEqual(session.status_code, 200)
        self.assertTrue(session.data["user"]["is_superuser"])
        self.assertEqual(
            sorted(session.data["user"]["permissions"]),
            sorted(CODES),
            "a superuser was not granted the whole catalogue",
        )
        self.assertTrue(session.data["user"]["all_events"])

    def test_account_without_a_role_is_told_so_rather_than_signed_in(self):
        UserRole.objects.filter(user=self.user).delete()
        forget(self.user)
        response = self.login()
        self.assertEqual(response.status_code, 403)
        self.assertEqual(AccessToken.objects.count(), 0)

    def test_a_code_works_once(self):
        challenge = self.login().data["challenge"]
        code = self.code_from(mail.outbox[0])
        payload = {"challenge": challenge, "code": code}

        self.assertEqual(self.client.post(self.verify_url, payload, format="json").status_code, 200)
        self.assertEqual(self.client.post(self.verify_url, payload, format="json").status_code, 400)

    def test_five_wrong_codes_burn_the_challenge(self):
        """Six digits is a million guesses; this is what puts them out of reach."""
        challenge = self.login().data["challenge"]
        real = self.code_from(mail.outbox[0])
        wrong = "000000" if real != "000000" else "111111"

        for _ in range(LoginChallenge.MAX_ATTEMPTS):
            self.client.post(
                self.verify_url, {"challenge": challenge, "code": wrong}, format="json"
            )

        response = self.client.post(
            self.verify_url, {"challenge": challenge, "code": real}, format="json"
        )
        self.assertEqual(response.status_code, 400, "the real code still worked after 5 failures")

    def test_an_expired_challenge_is_refused(self):
        challenge_token = self.login().data["challenge"]
        code = self.code_from(mail.outbox[0])

        challenge = LoginChallenge.objects.get()
        challenge.expires_at = timezone.now() - timedelta(seconds=1)
        challenge.save(update_fields=["expires_at"])

        response = self.client.post(
            self.verify_url, {"challenge": challenge_token, "code": code}, format="json"
        )
        self.assertEqual(response.status_code, 400)

    def test_a_challenge_id_from_elsewhere_does_not_work(self):
        self.login()
        code = self.code_from(mail.outbox[0])
        response = self.client.post(
            self.verify_url, {"challenge": "invented", "code": code}, format="json"
        )
        self.assertEqual(response.status_code, 400)

    def test_resending_retires_the_previous_code(self):
        challenge = self.login().data["challenge"]
        first = self.code_from(mail.outbox[0])

        fresh = self.resend(challenge).data["challenge"]
        second = self.code_from(mail.outbox[1])

        stale = self.client.post(
            self.verify_url, {"challenge": challenge, "code": first}, format="json"
        )
        self.assertEqual(stale.status_code, 400)

        good = self.client.post(
            self.verify_url, {"challenge": fresh, "code": second}, format="json"
        )
        self.assertEqual(good.status_code, 200)

    def test_an_expired_code_can_still_be_resent(self):
        """
        The whole point of the resend button.

        Refusing here is what sent organisers back to re-typing their password,
        which is how passwords end up on sticky notes. Nothing is given away:
        only the right password produces a challenge id in the first place.
        """
        challenge = self.login().data["challenge"]
        self.expire(challenge)

        response = self.resend(challenge)
        self.assertEqual(response.status_code, 200, response.data)

        fresh = response.data["challenge"]
        code = self.code_from(mail.outbox[1])
        signed_in = self.client.post(
            self.verify_url, {"challenge": fresh, "code": code}, format="json"
        )
        self.assertEqual(signed_in.status_code, 200)

    def test_a_burnt_attempt_counter_can_still_be_resent(self):
        """Five fat-fingered codes must not cost the password either."""
        challenge = self.login().data["challenge"]
        real = self.code_from(mail.outbox[0])
        wrong = "000000" if real != "000000" else "111111"

        for _ in range(LoginChallenge.MAX_ATTEMPTS):
            self.client.post(
                self.verify_url, {"challenge": challenge, "code": wrong}, format="json"
            )

        response = self.resend(challenge)
        self.assertEqual(response.status_code, 200, response.data)

        fresh = LoginChallenge.objects.get(challenge=response.data["challenge"])
        self.assertEqual(fresh.attempts, 0)

        signed_in = self.client.post(
            self.verify_url,
            {"challenge": fresh.challenge, "code": self.code_from(mail.outbox[1])},
            format="json",
        )
        self.assertEqual(signed_in.status_code, 200)

    def test_the_resend_chain_has_a_ceiling(self):
        """
        Each resend starts the five attempts over, so without a ceiling the
        limit could be refreshed indefinitely.
        """
        challenge = self.login().data["challenge"]

        for _ in range(LoginChallenge.MAX_RESENDS):
            response = self.resend(challenge)
            self.assertEqual(response.status_code, 200, response.data)
            challenge = response.data["challenge"]

        self.assertEqual(response.data["resends_left"], 0)

        spent = self.resend(challenge)
        self.assertEqual(spent.status_code, 400)
        self.assertEqual(spent.data["code"], "chain_exhausted")

    def test_the_resend_chain_also_has_a_deadline(self):
        """
        Otherwise a leaked challenge id is a permanent, password-free way to
        have codes emailed to somebody else's mailbox.
        """
        challenge = self.login().data["challenge"]

        row = LoginChallenge.objects.get(challenge=challenge)
        row.chain_started_at = timezone.now() - timedelta(
            minutes=settings.TWO_FACTOR_CHAIN_MINUTES + 1
        )
        row.save(update_fields=["chain_started_at"])

        response = self.resend(challenge)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], "chain_exhausted")

    def test_the_deadline_is_inherited_by_every_resend(self):
        """A chain must not be able to outrun its deadline by resending."""
        challenge = self.login().data["challenge"]
        started = LoginChallenge.objects.get(challenge=challenge).chain_started_at

        fresh = self.resend(challenge).data["challenge"]
        self.assertEqual(
            LoginChallenge.objects.get(challenge=fresh).chain_started_at, started
        )

    def test_a_used_challenge_cannot_be_resent(self):
        """
        The one thing `can_resend` must never allow: a challenge that already
        signed somebody in is spent, not merely stale.
        """
        challenge = self.login().data["challenge"]
        code = self.code_from(mail.outbox[0])
        self.client.post(self.verify_url, {"challenge": challenge, "code": code}, format="json")

        response = self.resend(challenge)
        self.assertEqual(response.status_code, 400)
        self.assertNotIn("code", response.data, "a spent sign-in was offered a new code")
        self.assertEqual(len(mail.outbox), 1)

    def test_a_superseded_challenge_cannot_be_resent_either(self):
        """No forking one chain into two live codes."""
        challenge = self.login().data["challenge"]
        self.resend(challenge)

        again = self.resend(challenge)
        self.assertEqual(again.status_code, 400)
        self.assertEqual(again.data["code"], "chain_exhausted")

    def test_a_failed_resend_leaves_the_sign_in_where_it_was(self):
        """
        If the new code could not be sent, the old challenge has to come back —
        otherwise the chain's only live link was just deleted and the person is
        stranded on a screen whose every button is now dead.
        """
        challenge = self.login().data["challenge"]
        code = self.code_from(mail.outbox[0])

        with self.settings(EMAIL_BACKEND="accounts.tests.BrokenEmailBackend"):
            response = self.resend(challenge)
        self.assertEqual(response.status_code, 503)

        self.assertEqual(LoginChallenge.objects.count(), 1)
        signed_in = self.client.post(
            self.verify_url, {"challenge": challenge, "code": code}, format="json"
        )
        self.assertEqual(signed_in.status_code, 200, "the original code stopped working")

    def test_two_factor_can_be_turned_off_per_account(self):
        self.user.two_factor_enabled = False
        self.user.save(update_fields=["two_factor_enabled"])
        response = self.login()
        self.assertIn("token", response.data)
        self.assertEqual(len(mail.outbox), 0)

    @override_settings(
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    )
    def test_a_failed_send_does_not_leave_a_dangling_challenge(self):
        """
        "Check your email" for a message that was never sent is the worst
        outcome: the person waits instead of retrying.
        """
        with self.settings(EMAIL_BACKEND="accounts.tests.BrokenEmailBackend"):
            response = self.login()
        self.assertEqual(response.status_code, 503)
        self.assertEqual(LoginChallenge.objects.count(), 0)

    @staticmethod
    def code_from(message):
        digits = [word for word in message.body.split() if word.isdigit() and len(word) == 6]
        assert digits, f"no six-digit code in the email:\n{message.body}"
        return digits[0]


class BrokenEmailBackend:
    """A mail backend that always fails, for the test above."""

    def __init__(self, *args, **kwargs):
        pass

    def send_messages(self, messages):
        raise OSError("the mail server is not answering")


class TokenTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.user = make_user()
        give_role(self.user, "reporting-officer", ["reports.view"])
        self.token, self.plain = AccessToken.objects.issue(self.user)
        self.me_url = reverse("accounts:me")

    def authenticate(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {self.plain}")

    def test_the_plain_token_is_not_stored(self):
        self.assertNotEqual(self.token.key_hash, self.plain)
        self.assertNotIn(self.plain, AccessToken.objects.values_list("key_hash", flat=True))

    def test_an_expired_token_is_refused(self):
        self.token.expires_at = timezone.now() - timedelta(seconds=1)
        self.token.save(update_fields=["expires_at"])
        self.authenticate()
        self.assertEqual(self.client.get(self.me_url).status_code, 401)

    def test_a_revoked_token_is_refused(self):
        self.token.revoke()
        self.authenticate()
        self.assertEqual(self.client.get(self.me_url).status_code, 401)

    def test_disabling_the_account_stops_an_issued_token(self):
        """
        Disabling a user must take effect now, not when their token expires.
        """
        self.user.is_active = False
        self.user.save(update_fields=["is_active"])
        self.authenticate()
        self.assertEqual(self.client.get(self.me_url).status_code, 401)

    def test_logout_revokes_only_the_token_used(self):
        _other, other_plain = AccessToken.objects.issue(self.user)
        self.authenticate()
        self.client.post(reverse("accounts:logout"))

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {other_plain}")
        self.assertEqual(self.client.get(self.me_url).status_code, 200)

    def test_logout_everywhere_revokes_all_of_them(self):
        _other, other_plain = AccessToken.objects.issue(self.user)
        self.authenticate()
        self.client.post(reverse("accounts:logout-everywhere"))

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {other_plain}")
        self.assertEqual(self.client.get(self.me_url).status_code, 401)

    def test_garbage_headers_are_refused_not_crashed_on(self):
        for header in ["Bearer", "Bearer a b", "Token abc", "Bearer nonsense"]:
            self.client.credentials(HTTP_AUTHORIZATION=header)
            self.assertIn(self.client.get(self.me_url).status_code, (401, 403), header)


class AccessTests(ApiTestCase):
    """`Access = Role Permission AND Event Assignment`."""

    def setUp(self):
        super().setUp()
        self.harare = Event.objects.create(code="HRE26", name="Harare 2026")
        self.nyc = Event.objects.create(code="NYC26", name="NYC 2026")
        self.officer = make_user("officer@aogzim.org.zw")
        give_role(self.officer, "registration-officer", ["registrations.view"])
        EventUserAssignment.objects.create(event=self.harare, user=self.officer)
        forget(self.officer)

    def test_permission_applies_only_to_assigned_events(self):
        self.assertTrue(has_permission(self.officer, "registrations.view", self.harare))
        self.assertFalse(has_permission(self.officer, "registrations.view", self.nyc))

    def test_a_permission_the_role_lacks_is_refused_everywhere(self):
        self.assertFalse(has_permission(self.officer, "reports.financial", self.harare))

    def test_all_events_roles_skip_assignment(self):
        finance = make_user("finance@aogzim.org.zw")
        give_role(finance, "finance-officer", ["reports.financial"], all_events=True)
        self.assertTrue(has_permission(finance, "reports.financial", self.nyc))

    def test_a_superuser_passes_everything(self):
        root = User.objects.create_superuser(
            email="root@aogzim.org.zw", password="pw", full_name="Root"
        )
        for code in CODES:
            self.assertTrue(has_permission(root, code, self.nyc), code)

    def test_anonymous_and_disabled_users_hold_nothing(self):
        self.assertFalse(has_permission(None, "events.view"))
        self.officer.is_active = False
        self.officer.save(update_fields=["is_active"])
        forget(self.officer)
        self.assertFalse(has_permission(self.officer, "registrations.view", self.harare))

    def test_visible_events_hides_unassigned_ones(self):
        give_role(self.officer, "registration-officer", ["registrations.view", "events.view"])
        visible = visible_events(self.officer, Event.objects.all())
        self.assertEqual(list(visible), [self.harare])

    def test_revoking_a_role_takes_effect_immediately(self):
        """
        Grants are cached for a minute. `forget` is what stops a revoked role
        from remaining in force while an administrator watches.
        """
        self.assertTrue(has_permission(self.officer, "registrations.view", self.harare))
        UserRole.objects.filter(user=self.officer).delete()
        forget(self.officer)
        self.assertFalse(has_permission(self.officer, "registrations.view", self.harare))

    def test_permission_map_covers_the_whole_catalogue(self):
        answers = permission_map(self.officer, self.harare)
        self.assertEqual(set(answers), set(CODES))
        self.assertTrue(answers["registrations.view"])
        self.assertFalse(answers["reports.financial"])


class PermissionClassTests(ApiTestCase):
    """The DRF classes, which are where a forgotten check would actually bite."""

    def setUp(self):
        super().setUp()
        self.factory = APIRequestFactory()
        self.event = Event.objects.create(code="HRE26", name="Harare 2026")
        self.user = make_user()
        give_role(self.user, "registration-officer", ["registrations.view"])

    def request(self):
        request = self.factory.get("/")
        request.user = self.user
        return request

    def test_a_view_with_no_declared_permission_is_refused(self):
        """
        Failing closed. A view behind HasPermission that names no code is a
        bug, and this makes it one that is found rather than one that quietly
        opens an endpoint.
        """
        from rest_framework.exceptions import PermissionDenied

        class Nameless:
            pass

        with self.assertRaises(PermissionDenied):
            HasPermission().has_permission(self.request(), Nameless())

    def test_event_permission_reads_the_event_from_the_view(self):
        from rest_framework.exceptions import PermissionDenied

        event = self.event

        class Scoped:
            required_permission = "registrations.view"

            def get_event(self):
                return event

        with self.assertRaises(PermissionDenied):
            EventPermission().has_permission(self.request(), Scoped())

        EventUserAssignment.objects.create(event=event, user=self.user)
        forget(self.user)
        self.assertTrue(EventPermission().has_permission(self.request(), Scoped()))

    def test_not_assigned_says_so_rather_than_blaming_the_role(self):
        event = self.event

        class Scoped:
            required_permission = "registrations.view"

            def get_event(self):
                return event

        from rest_framework.exceptions import PermissionDenied

        with self.assertRaises(PermissionDenied) as caught:
            EventPermission().has_permission(self.request(), Scoped())
        self.assertIn("not assigned", str(caught.exception).lower())


class SeedTests(ApiTestCase):
    def test_seeding_twice_changes_nothing(self):
        from django.core.management import call_command
        from io import StringIO

        call_command("seed_rbac", stdout=StringIO())
        first = (Permission.objects.count(), Role.objects.count())
        call_command("seed_rbac", stdout=StringIO())
        self.assertEqual((Permission.objects.count(), Role.objects.count()), first)

    def test_seeding_restores_a_system_role_that_was_edited(self):
        from django.core.management import call_command
        from io import StringIO

        call_command("seed_rbac", stdout=StringIO())
        role = Role.objects.get(slug="gate")
        role.permissions.clear()

        call_command("seed_rbac", stdout=StringIO())
        role.refresh_from_db()
        self.assertGreater(role.permissions.count(), 0)

    def test_a_retired_role_hands_its_people_on_and_goes(self):
        """The first release's Secretary, Logistics, Desk and Viewer roles."""
        from io import StringIO

        from django.core.management import call_command

        from audit.models import AuditLog
        from common.factories import priced_event
        from events.models import EventUserAssignment

        from .models import User

        event, _ = priced_event()
        old = Role.objects.create(name="Secretary / Programme", slug="secretary", kind=Role.EVENT, is_system=True)
        person = User.objects.create_user(email="sec@example.com", password="pw", full_name="Sec")
        EventUserAssignment.objects.create(event=event, user=person, role=old)
        # A role somebody made by hand is not the seed's to remove.
        Role.objects.create(name="Logistics (ours)", slug="logistics", kind=Role.EVENT, is_system=False)

        call_command("seed_rbac", stdout=StringIO())

        self.assertFalse(Role.objects.filter(slug="secretary").exists())
        self.assertTrue(Role.objects.filter(slug="logistics").exists())
        assignment = EventUserAssignment.objects.get(user=person)
        self.assertEqual(assignment.role.slug, "event-administrator")
        entry = AuditLog.objects.get(action="roles.retire")
        self.assertIn("Sec on", entry.summary)
