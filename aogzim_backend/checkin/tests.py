"""
The gate.

The rules that matter on the day: the right people get in once per day, the
wrong ones are stopped with a reason the gate can act on, an offline phone's
queue uploaded twice counts nobody twice, and a region-limited scanner cannot
reach beyond their region.
"""

import datetime
import uuid
from io import StringIO

from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from accounts.access import forget
from accounts.models import AccessToken, Permission, Role, User, UserRole
from audit.models import AuditLog
from common.factories import make_attendee, make_contact, make_registration, priced_event
from common.testing import ApiTestCase
from events.models import EventUserAssignment
from org.models import Region
from registrations.models import Registration

from .models import CheckIn
from .services import check_in


class GateCase(ApiTestCase):
    def setUp(self):
        super().setUp()
        call_command("seed_rbac", stdout=StringIO())
        self.event, self.categories = priced_event(code="NYC26", name="NYC 2026")
        self.other_event, other_categories = priced_event(code="WS26", name="Winter School")
        self.masvingo = Region.objects.create(name="Masvingo")
        self.gokwe = Region.objects.create(name="Gokwe")

        self.paid = self.registration("Rudo", "0771111111", region=self.masvingo)
        self.unpaid = self.registration(
            "Tapiwa", "0772222222", region=self.gokwe, status=Registration.Status.PENDING
        )
        self.cancelled = self.registration(
            "Farai", "0773333333", region=self.masvingo, status=Registration.Status.CANCELLED
        )
        contact = make_contact(full_name="Other", phone="0774444444")
        self.elsewhere = make_registration(
            self.other_event,
            other_categories["Adult"],
            make_attendee(contact, full_name="Other"),
            status=Registration.Status.CONFIRMED,
        )

        self.gate = self.staff("gate@example.com", "gate")
        self.sign_in(self.gate)

    def registration(self, name, phone, region, status=Registration.Status.CONFIRMED):
        contact = make_contact(full_name=name, phone=phone)
        return make_registration(
            self.event,
            self.categories["Adult"],
            make_attendee(contact, full_name=name),
            region=region,
            status=status,
        )

    def staff(self, email, event_role, region=None):
        user = User.objects.create_user(
            email=email, password="pw", full_name=email.split("@")[0].title(), region=region
        )
        EventUserAssignment.objects.create(
            event=self.event, user=user, role=Role.objects.get(slug=event_role)
        )
        forget(user)
        return user

    def sign_in(self, user):
        _token, plain = AccessToken.objects.issue(user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {plain}")

    def url(self, name, **kwargs):
        return reverse(f"events:{name}", kwargs={"event_id": self.event.pk, **kwargs})

    def scan(self, reference, **extra):
        body = {"scans": [{"reference": reference, "client_id": str(uuid.uuid4()), **extra}]}
        response = self.client.post(self.url("checkin-scans"), body, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        return response.data["results"][0]


class RuleTests(GateCase):
    def test_a_confirmed_registration_is_admitted(self):
        result = self.scan(self.paid.reference)
        self.assertEqual(result["status"], "admitted")
        self.assertEqual(result["person"]["name"], "Rudo")
        self.assertEqual(CheckIn.objects.count(), 1)

    def test_the_reference_is_not_case_sensitive(self):
        self.assertEqual(self.scan(self.paid.reference.lower())["status"], "admitted")

    def test_a_second_scan_the_same_day_is_already_in(self):
        self.scan(self.paid.reference)
        result = self.scan(self.paid.reference)
        self.assertEqual(result["status"], "already")
        self.assertIn("already in", result["message"])
        self.assertEqual(CheckIn.objects.count(), 1)

    def test_each_day_counts_separately(self):
        # Yesterday's arrival, then today's: two days, two rows.
        check_in(event=self.event, reference=self.paid.reference, user=self.gate)
        CheckIn.objects.update(day=timezone.localdate() - datetime.timedelta(days=1))
        self.assertEqual(self.scan(self.paid.reference)["status"], "admitted")
        self.assertEqual(CheckIn.objects.count(), 2)

    def test_unpaid_is_refused_with_the_amount(self):
        result = self.scan(self.unpaid.reference)
        self.assertEqual(result["status"], "refused")
        self.assertEqual(result["code"], "unpaid")
        self.assertIn("20", result["message"])

    def test_cancelled_is_refused(self):
        result = self.scan(self.cancelled.reference)
        self.assertEqual((result["status"], result["code"]), ("refused", "cancelled"))

    def test_another_events_badge_is_simply_not_found(self):
        result = self.scan(self.elsewhere.reference)
        self.assertEqual((result["status"], result["code"]), ("refused", "not_found"))
        self.assertIsNone(result["person"])

    def test_nonsense_is_not_found(self):
        self.assertEqual(self.scan("NOT-A-REF")["code"], "not_found")


class OfflineTests(GateCase):
    def test_the_same_upload_twice_counts_once(self):
        client_id = str(uuid.uuid4())
        body = {"scans": [{"reference": self.paid.reference, "client_id": client_id}]}
        first = self.client.post(self.url("checkin-scans"), body, format="json")
        second = self.client.post(self.url("checkin-scans"), body, format="json")
        self.assertEqual(first.data["results"][0]["status"], "admitted")
        self.assertEqual(second.data["results"][0]["status"], "admitted")
        self.assertEqual(CheckIn.objects.count(), 1)

    def test_an_offline_scan_keeps_the_time_it_happened(self):
        earlier = timezone.now() - datetime.timedelta(hours=3)
        self.scan(self.paid.reference, scanned_at=earlier.isoformat())
        recorded = CheckIn.objects.get()
        self.assertLess(abs((recorded.scanned_at - earlier).total_seconds()), 1)

    def test_a_wildly_wrong_device_clock_is_not_believed(self):
        self.scan(self.paid.reference, scanned_at="2001-01-01T08:00:00Z")
        recorded = CheckIn.objects.get()
        self.assertEqual(recorded.scanned_at.year, timezone.now().year)

    def test_one_bad_scan_does_not_refuse_the_rest_of_the_queue(self):
        body = {
            "scans": [
                {"reference": "NOPE", "client_id": str(uuid.uuid4())},
                {"reference": self.paid.reference, "client_id": str(uuid.uuid4())},
            ]
        }
        response = self.client.post(self.url("checkin-scans"), body, format="json")
        statuses = [row["status"] for row in response.data["results"]]
        self.assertEqual(statuses, ["refused", "admitted"])

    def test_the_roster_lists_everyone_with_what_to_do(self):
        response = self.client.get(self.url("checkin-roster"))
        states = {row["name"]: row["state"] for row in response.data["people"]}
        self.assertEqual(states, {"Rudo": "admit", "Tapiwa": "unpaid", "Farai": "cancelled"})

    def test_the_roster_says_who_is_already_in(self):
        self.scan(self.paid.reference)
        response = self.client.get(self.url("checkin-roster"))
        self.assertEqual(response.data["checked_in"], [self.paid.reference])


class UndoTests(GateCase):
    def test_undo_lets_them_be_scanned_again_and_keeps_the_record(self):
        result = self.scan(self.paid.reference)
        self.client.post(self.url("checkin-undo", pk=result["checkin"]))
        self.assertEqual(self.scan(self.paid.reference)["status"], "admitted")
        self.assertEqual(CheckIn.objects.count(), 2)
        self.assertEqual(CheckIn.objects.filter(undone_at__isnull=False).count(), 1)

    def test_undo_is_audited(self):
        result = self.scan(self.paid.reference)
        self.client.post(self.url("checkin-undo", pk=result["checkin"]))
        self.assertTrue(
            AuditLog.objects.filter(summary__contains="undid the check-in of Rudo").exists()
        )


class AttendanceTests(GateCase):
    def test_counts_for_the_day(self):
        self.scan(self.paid.reference)
        response = self.client.get(self.url("attendance"))
        self.assertEqual(response.data["expected"], 1)
        self.assertEqual(response.data["on_day"], 1)
        self.assertEqual(response.data["by_region"], [{"label": "Masvingo", "count": 1}])
        self.assertEqual(response.data["recent"][0]["name"], "Rudo")


class AccessTests(GateCase):
    def test_the_gate_sees_no_money(self):
        response = self.client.get(self.url("payment-list"))
        self.assertEqual(response.status_code, 403)

    def test_seeing_attendance_is_not_permission_to_scan(self):
        # No standard role sees attendance without scanning; a hand-made one
        # shows the two permissions are checked separately.
        watcher = Role.objects.create(name="Attendance only", slug="attendance-only", kind=Role.EVENT)
        watcher.permissions.set(Permission.objects.filter(code__in=["events.view", "checkin.view"]))
        viewer = self.staff("viewer@example.com", "attendance-only")
        self.sign_in(viewer)
        self.assertEqual(self.client.get(self.url("attendance")).status_code, 200)
        body = {"scans": [{"reference": self.paid.reference, "client_id": str(uuid.uuid4())}]}
        self.assertEqual(
            self.client.post(self.url("checkin-scans"), body, format="json").status_code, 403
        )

    def test_the_gate_of_another_event_cannot_scan_here(self):
        stranger = User.objects.create_user(
            email="s@example.com", password="pw", full_name="Stranger"
        )
        EventUserAssignment.objects.create(
            event=self.other_event, user=stranger, role=Role.objects.get(slug="gate")
        )
        self.sign_in(stranger)
        self.assertEqual(self.client.get(self.url("checkin-roster")).status_code, 403)

    def test_a_region_limited_scanner_stays_in_their_region(self):
        organiser = self.staff("org@example.com", "ministry-organiser", region=self.gokwe)
        self.sign_in(organiser)

        names = [row["name"] for row in self.client.get(self.url("checkin-roster")).data["people"]]
        self.assertEqual(names, ["Tapiwa"])
        self.assertEqual(self.scan(self.paid.reference)["code"], "not_found")

    def test_an_upload_is_audited_once(self):
        body = {
            "scans": [
                {"reference": self.paid.reference, "client_id": str(uuid.uuid4())},
            ]
        }
        self.client.post(self.url("checkin-scans"), body, format="json")
        entries = AuditLog.objects.filter(action="checkin.scan")
        self.assertEqual(entries.count(), 1)
        self.assertIn("checked in 1 person", entries.first().summary)


class BadgeTests(GateCase):
    def test_badges_are_for_confirmed_registrations_only(self):
        desk = self.staff("desk@example.com", "event-administrator")
        self.sign_in(desk)
        response = self.client.get(self.url("badges"))
        self.assertEqual([row["name"] for row in response.data["people"]], ["Rudo"])
