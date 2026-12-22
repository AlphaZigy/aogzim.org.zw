"""
The audit log's chain: an entry altered or removed afterwards must show.

These tests do to the table what the application never does — update and
delete rows directly, as a database shell or a script would — and check the
chain catches each.
"""

from decimal import Decimal
from io import StringIO

from django.core import mail
from django.core.management import CommandError, call_command
from django.test import RequestFactory, override_settings

from common.factories import priced_event
from common.testing import ApiTestCase


class ChainTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        from accounts.models import User

        self.user = User.objects.create_user(
            email="sarah@aogzim.org.zw", password="pw", full_name="Sarah Ncube"
        )
        self.event, _categories = priced_event()

    def write(self, count=3):
        from audit.record import record

        return [
            record("payments.record_cash", f"Took ${n}0 cash", actor=self.user, event=self.event,
                   changes={"amount": [None, f"{n}0.00"]})
            for n in range(1, count + 1)
        ]

    def test_entries_are_numbered_and_linked(self):
        from audit.chain import GENESIS, verify

        first, second, third = self.write()
        self.assertEqual([first.seq, second.seq, third.seq], [1, 2, 3])
        self.assertEqual(first.prev_hash, GENESIS)
        self.assertEqual(second.prev_hash, first.hash)
        self.assertEqual(third.prev_hash, second.hash)
        verdict = verify()
        self.assertTrue(verdict.ok, verdict.sentence())
        self.assertEqual(verdict.checked, 3)
        self.assertEqual(verdict.head_hash, third.hash)

    def test_an_edit_in_the_database_is_caught(self):
        from audit.chain import verify
        from audit.models import AuditLog

        _first, second, _third = self.write()
        AuditLog.objects.filter(pk=second.pk).update(summary="Took $2 cash")
        verdict = verify()
        self.assertFalse(verdict.ok)
        self.assertEqual(verdict.broken_at, second.seq)
        self.assertIn("changed", verdict.problem)

    def test_an_edit_to_the_amounts_is_caught(self):
        from audit.chain import verify
        from audit.models import AuditLog

        _first, second, _third = self.write()
        AuditLog.objects.filter(pk=second.pk).update(changes={"amount": [None, "2.00"]})
        self.assertEqual(verify().broken_at, second.seq)

    def test_a_deletion_in_the_database_is_caught(self):
        from audit.chain import verify
        from audit.models import AuditLog

        _first, second, _third = self.write()
        # QuerySet.delete skips the model's refusal, as raw SQL would.
        AuditLog.objects.filter(pk=second.pk).delete()
        verdict = verify()
        self.assertFalse(verdict.ok)
        self.assertEqual(verdict.broken_at, second.seq)
        self.assertIn("missing", verdict.problem)

    def test_a_rehash_without_the_key_is_caught(self):
        """Recomputing the hashes needs the key; with any other key they fail."""
        from audit.chain import digest, verify
        from audit.models import AuditLog

        _first, second, _third = self.write()
        second.summary = "Took $2 cash"
        forged = digest(second.prev_hash, second, key="a guess")
        AuditLog.objects.filter(pk=second.pk).update(summary=second.summary, hash=forged)
        self.assertFalse(verify().ok)

    def test_removing_a_user_or_event_does_not_break_it(self):
        """The database clears those links on delete; the hash does not cover them."""
        from audit.chain import verify
        from audit.models import AuditLog

        self.write()
        self.user.delete()
        self.assertTrue(verify().ok)
        self.assertTrue(all(e.actor_ref for e in AuditLog.objects.all()))

    def test_awkward_values_survive_the_round_trip(self):
        from audit.chain import verify
        from audit.record import record

        request = RequestFactory().post("/", REMOTE_ADDR="2001:0db8:0000:0000:0000:0000:0000:0001")
        request.user = self.user
        record("finance.record", "Decimal, tuple and IPv6", request=request,
               changes={"amount": (Decimal("12.50"), Decimal("15.00")), 3: "number key"})
        self.assertTrue(verify().ok, verify().sentence())

    @override_settings(AUDIT_CHAIN_KEY="a different key")
    def test_a_changed_key_fails_every_entry(self):
        """Why the key must never change: see AUDIT_CHAIN_KEY in settings."""
        from audit.chain import verify

        with self.settings(AUDIT_CHAIN_KEY="the original key"):
            self.write(1)
        self.assertEqual(verify().broken_at, 1)

    def test_a_seal_is_checked_against_the_stored_hash(self):
        from audit.chain import check_seal

        entries = self.write()
        self.assertTrue(check_seal(entries[1].seq, entries[1].hash)[0])
        ok, sentence = check_seal(entries[1].seq, "0" * 64)
        self.assertFalse(ok)
        self.assertIn("rewritten", sentence)
        ok, sentence = check_seal(99, entries[1].hash)
        self.assertFalse(ok)
        self.assertIn("cut short", sentence)


class CommandTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        from audit.record import record

        self.entries = [record("events.update", f"Change {n}") for n in range(3)]

    def test_verify_reports_a_good_chain(self):
        out = StringIO()
        call_command("verify_audit", stdout=out)
        self.assertIn("All 3 entries check out", out.getvalue())

    def test_verify_fails_loudly_on_a_broken_chain(self):
        from audit.models import AuditLog

        AuditLog.objects.filter(seq=2).update(summary="nothing to see")
        with self.assertRaisesMessage(CommandError, "#2"):
            call_command("verify_audit", stdout=StringIO())

    def test_verify_checks_an_emailed_seal(self):
        seal = f"{self.entries[2].seq}:{self.entries[2].hash}"
        out = StringIO()
        call_command("verify_audit", "--seal", seal, stdout=out)
        self.assertIn("matches the seal", out.getvalue())
        with self.assertRaises(CommandError):
            call_command("verify_audit", "--seal", f"2:{'f' * 64}", stdout=StringIO())

    @override_settings(AUDIT_SEAL_EMAILS=["treasurer@aogzim.org.zw"])
    def test_the_seal_is_emailed_and_recorded(self):
        from audit.models import AuditLog

        call_command("audit_seal", stdout=StringIO())
        sealed = AuditLog.objects.get(action="audit.seal")
        self.assertEqual(sealed.changes["seq"], 3)
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ["treasurer@aogzim.org.zw"])
        # The emailed seal is the seal entry's own number and hash.
        self.assertIn(f"{sealed.seq}:{sealed.hash}", message.body)

    @override_settings(AUDIT_SEAL_EMAILS=["treasurer@aogzim.org.zw"])
    def test_a_broken_chain_is_emailed_as_a_warning(self):
        from audit.models import AuditLog

        AuditLog.objects.filter(seq=2).delete()
        with self.assertRaises(SystemExit):
            call_command("audit_seal", stdout=StringIO(), stderr=StringIO())
        self.assertTrue(mail.outbox[0].subject.startswith("WARNING"))
        self.assertIn("#2", mail.outbox[0].body)
