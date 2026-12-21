"""
The audit log.

Section 11.3 requires entries that are not casually editable or deletable, and
that keep meaning after the person who made them is gone.
"""

from common.factories import priced_event
from common.testing import ApiTestCase


class RecordTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        from accounts.models import User

        self.user = User.objects.create_user(
            email="sarah@aogzim.org.zw", password="pw", full_name="Sarah Ncube"
        )
        self.event, _categories = priced_event()

    def test_an_entry_reads_as_a_sentence(self):
        from audit.record import record

        entry = record(
            "pricing.update",
            "Sarah Ncube changed NYC 2026 Youth price $15 -> $20",
            actor=self.user,
            event=self.event,
        )
        self.assertIn("Youth price", str(entry))
        self.assertIn("Sarah Ncube", str(entry))

    def test_the_actor_name_survives_the_account(self):
        """
        "None changed the Youth price" is worth very little six months later.
        """
        from audit.models import AuditLog
        from audit.record import record

        record("pricing.update", "changed a price", actor=self.user)
        self.user.delete()

        entry = AuditLog.objects.get()
        self.assertIsNone(entry.actor)
        self.assertEqual(entry.actor_label, "Sarah Ncube")

    def test_the_target_is_named_even_after_it_is_gone(self):
        from audit.models import AuditLog
        from audit.record import record

        record("events.delete", "removed an event", actor=self.user, target=self.event)
        entry = AuditLog.objects.get()

        self.assertEqual(entry.target_type, "Event")
        self.assertEqual(entry.target_id, str(self.event.pk))
        self.assertIn("NYC26", entry.target_label)

    def test_an_entry_cannot_be_edited(self):
        from audit.record import record

        entry = record("pricing.update", "changed a price", actor=self.user)
        entry.summary = "did nothing at all"
        with self.assertRaises(ValueError):
            entry.save()

    def test_an_entry_cannot_be_deleted(self):
        from audit.record import record

        entry = record("pricing.update", "changed a price", actor=self.user)
        with self.assertRaises(ValueError):
            entry.delete()

    def test_a_failure_to_log_does_not_fail_the_action(self):
        """
        An organiser taking cash at a desk must not be told the payment failed
        because the log table was locked.
        """
        from unittest.mock import patch

        from audit.record import record

        with patch("audit.models.AuditLog.objects.create", side_effect=OSError("locked")):
            self.assertIsNone(record("payments.record_cash", "took $20", actor=self.user))

    def test_diff_reports_only_what_changed(self):
        from audit.record import diff

        before = {"amount": 15, "currency": "USD", "name": "Youth"}
        after = {"amount": 20, "currency": "USD", "name": "Youth"}
        self.assertEqual(diff(before, after, ["amount", "currency", "name"]), {"amount": [15, 20]})

    def test_diff_keeps_decimals_json_safe(self):
        from decimal import Decimal

        from audit.record import diff

        changed = diff({"amount": Decimal("15.00")}, {"amount": Decimal("20.00")}, ["amount"])
        self.assertEqual(changed, {"amount": ["15.00", "20.00"]})

    def test_the_client_ip_prefers_the_forwarded_header(self):
        from django.test import RequestFactory

        from audit.record import client_ip

        request = RequestFactory().get("/", HTTP_X_FORWARDED_FOR="41.2.3.4, 10.0.0.1")
        self.assertEqual(client_ip(request), "41.2.3.4")
