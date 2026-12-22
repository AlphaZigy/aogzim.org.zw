"""
Correcting people's details, and downloading the list.

A correction is never a quiet overwrite: it keeps what was there, who changed
it, when and why, and it is in the audit chain. An organiser who looks after
one region corrects their own people and cannot move anybody elsewhere. A
download is recorded before it is made, and holds only what the screen shows.
"""

from io import BytesIO, StringIO

from django.core.management import call_command
from django.urls import reverse

from accounts.access import forget
from accounts.models import AccessToken, Role, User
from audit.models import AuditLog
from common.factories import make_attendee, make_contact, make_registration, priced_event
from common.testing import ApiTestCase
from events.models import EventUserAssignment
from org.models import Assembly, Region
from registrations.models import Correction


class CorrectionCase(ApiTestCase):
    def setUp(self):
        super().setUp()
        call_command("seed_rbac", stdout=StringIO())
        self.event, self.categories = priced_event(code="NYC26", name="NYC 2026")
        self.masvingo = Region.objects.create(name="Masvingo")
        self.gokwe = Region.objects.create(name="Gokwe")
        self.mucheke = Assembly.objects.create(name="Mucheke", region=self.masvingo)
        self.rujeko = Assembly.objects.create(name="Rujeko", region=self.masvingo)
        self.nembudziya = Assembly.objects.create(name="Nembudziya", region=self.gokwe)

        self.contact = make_contact("Jane Doe", "0771234567")
        self.mine = make_registration(
            self.event, self.categories["Adult"], make_attendee(self.contact, "Tendai Moyp"),
            region=self.masvingo, assembly=self.mucheke,
        )
        self.theirs = make_registration(
            self.event, self.categories["Adult"],
            make_attendee(make_contact("Rudo Banda", "0779999999"), "Rudo Banda"),
            region=self.gokwe,
        )
        self.organiser = self.person("org@example.com", "ministry-organiser", self.masvingo)
        self.whole = self.person("whole@example.com", "event-administrator")

    def person(self, email, slug, region=None):
        user = User.objects.create_user(
            email=email, password="pw", full_name=email.split("@")[0].title(), region=region
        )
        EventUserAssignment.objects.create(
            event=self.event, user=user, role=Role.objects.get(slug=slug)
        )
        forget(user)
        return user

    def as_(self, user):
        _token, plain = AccessToken.objects.issue(user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {plain}")

    def correct(self, registration, by=None, **body):
        self.as_(by or self.organiser)
        return self.client.post(
            reverse("registrations:corrections", kwargs={"reference": registration.reference}),
            body,
            format="json",
        )


class CorrectionTests(CorrectionCase):
    def test_a_misspelt_name_is_corrected_and_the_old_one_kept(self):
        response = self.correct(self.mine, attendee_name="Tendai  Moyo ",
                                reason="Spelling, per her ID")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["registration"]["attendee_name"], "Tendai Moyo")
        self.assertEqual(response.data["registration"]["corrections"], 1)

        row = Correction.objects.get()
        self.assertEqual((row.before, row.after), ("Tendai Moyp", "Tendai Moyo"))
        self.assertEqual(row.made_by, self.organiser)
        self.assertEqual(row.reason, "Spelling, per her ID")

        entry = AuditLog.objects.get(action="registrations.correct")
        self.assertEqual(entry.changes["attendee_name"], ["Tendai Moyp", "Tendai Moyo"])
        self.assertIn("Org", entry.summary)

    def test_a_reason_is_required(self):
        response = self.correct(self.mine, attendee_name="Tendai Moyo", reason="  ")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Correction.objects.exists())

    def test_nothing_different_records_nothing(self):
        response = self.correct(self.mine, attendee_name="Tendai Moyp", reason="checking")
        self.assertEqual(response.data["changed"], 0)
        self.assertFalse(Correction.objects.exists())
        self.assertFalse(AuditLog.objects.filter(action="registrations.correct").exists())

    def test_the_history_reads_back_newest_first(self):
        self.correct(self.mine, attendee_name="Tendai Moyo", reason="Spelling")
        self.correct(self.mine, gender="female", attendee_phone="0772 111 222",
                     reason="She called")
        self.as_(self.organiser)
        history = self.client.get(
            reverse("registrations:corrections", kwargs={"reference": self.mine.reference})
        ).data
        self.assertEqual({h["label"] for h in history[:2]}, {"Gender", "Own phone"})
        self.assertEqual(history[-1]["label"], "Name")
        phone = next(h for h in history if h["label"] == "Own phone")
        self.assertEqual(phone["after"], "+263772111222")
        gender = next(h for h in history if h["label"] == "Gender")
        self.assertEqual(gender["after"], "Female")

    def test_a_new_assembly_in_the_same_region_is_fine(self):
        response = self.correct(self.mine, assembly=self.rujeko.pk, reason="Moved assembly")
        self.assertEqual(response.status_code, 200, response.data)
        self.mine.refresh_from_db()
        self.assertEqual(self.mine.assembly, self.rujeko)
        self.assertEqual(self.mine.attendee.assembly, self.rujeko)

    def test_a_region_organiser_cannot_move_somebody_out(self):
        response = self.correct(self.mine, assembly=self.nembudziya.pk, reason="Moved")
        self.assertEqual(response.status_code, 400)
        self.assertIn("region", response.data)
        self.mine.refresh_from_db()
        self.assertEqual(self.mine.region, self.masvingo)

    def test_a_whole_event_organiser_can_move_them(self):
        response = self.correct(self.mine, by=self.whole, assembly=self.nembudziya.pk,
                                reason="Transferred to Gokwe")
        self.assertEqual(response.status_code, 200, response.data)
        self.mine.refresh_from_db()
        self.assertEqual((self.mine.region, self.mine.assembly), (self.gokwe, self.nembudziya))
        self.assertEqual(Correction.objects.count(), 2)  # the assembly and its region

    def test_another_regions_people_are_not_there(self):
        response = self.correct(self.theirs, attendee_name="R. Banda", reason="x")
        self.assertEqual(response.status_code, 404)

    def test_the_price_is_not_a_correction(self):
        response = self.correct(self.mine, amount="1.00", reason="discount")
        self.assertEqual(response.status_code, 200)
        self.mine.refresh_from_db()
        self.assertEqual(int(self.mine.amount), 20)

    def test_a_gate_helper_cannot_correct(self):
        gate = self.person("gate@example.com", "gate")
        response = self.correct(self.mine, by=gate, attendee_name="X", reason="x")
        self.assertEqual(response.status_code, 403)


class ExportTests(CorrectionCase):
    def download(self, by, **params):
        self.as_(by)
        return self.client.get(
            reverse("events:registration-export", kwargs={"event_id": self.event.pk}), params
        )

    def test_a_region_organiser_downloads_their_own_people_only(self):
        from openpyxl import load_workbook

        response = self.download(self.organiser)
        self.assertEqual(response.status_code, 200)
        sheet = load_workbook(BytesIO(response.content)).active
        names = [row[1] for row in sheet.iter_rows(min_row=6, values_only=True)]
        self.assertEqual(names, ["Tendai Moyp"])

        entry = AuditLog.objects.get(action="reports.export")
        self.assertEqual(entry.changes["rows"], 1)
        self.assertEqual(entry.changes["region"], self.masvingo.pk)

    def test_the_whole_event_and_the_pdf(self):
        response = self.download(self.whole, **{"as": "pdf"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.content.startswith(b"%PDF"))
        self.assertEqual(AuditLog.objects.get(action="reports.export").changes["rows"], 2)

    def test_filters_apply_to_the_download(self):
        from openpyxl import load_workbook

        response = self.download(self.whole, q="Rudo")
        sheet = load_workbook(BytesIO(response.content)).active
        names = [row[1] for row in sheet.iter_rows(min_row=6, values_only=True)]
        self.assertEqual(names, ["Rudo Banda"])

    def test_an_unknown_format_is_refused(self):
        self.assertEqual(self.download(self.whole, **{"as": "doc"}).status_code, 400)

    def test_a_gate_helper_cannot_download_the_list(self):
        gate = self.person("gate@example.com", "gate")
        self.assertEqual(self.download(gate).status_code, 403)
