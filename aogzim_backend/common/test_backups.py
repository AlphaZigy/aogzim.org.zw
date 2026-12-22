"""
A backup is only a backup if it restores. These make one from the test
database and restore it into a scratch database in a separate process — the
same path the weekly cron job takes.
"""

import gzip
import json
import tempfile
from pathlib import Path

from django.test import TransactionTestCase, override_settings

from audit.record import record
from common import backups
from common.factories import make_attendee, make_contact, make_registration, priced_event


class BackupTests(TransactionTestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="aogzim-backups-test-")
        self.settings_override = override_settings(BACKUP_DIR=self.folder, BACKUP_KEEP=2)
        self.settings_override.enable()
        event, cats = priced_event(code="BK26", name="Backup Camp")
        contact = make_contact("Ndlovu’s Family → Gweru", "0771999000")
        make_registration(event, cats["Adult"], make_attendee(contact, "Thandiwe Ndlovu"))
        record("test.entry", "Written at a microsecond the backup must keep.")

    def tearDown(self):
        self.settings_override.disable()

    def test_a_backup_restores_exactly(self):
        manifest = backups.make_backup()
        path = Path(self.folder) / manifest["file"]
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn("Ndlovu’s Family → Gweru", text)
        self.assertGreater(manifest["counts"]["registrations.registration"], 0)

        result = backups.check_backup()
        self.assertTrue(result["ok"], result.get("problem"))
        self.assertTrue(result["audit_ok"])
        self.assertEqual(result["differences"], {})
        status = json.loads((Path(self.folder) / backups.CHECK_STATUS).read_text(encoding="utf-8"))
        self.assertTrue(status["ok"])
        self.assertEqual([c[1] for c in backups.health()], ["good", "good"])

    def test_a_damaged_backup_is_caught(self):
        manifest = backups.make_backup()
        path = Path(self.folder) / manifest["file"]
        path.write_bytes(path.read_bytes()[:-20] + b"x" * 20)
        result = backups.check_backup()
        self.assertFalse(result["ok"])
        self.assertIn("checksum", result["problem"])
        self.assertEqual(dict((c[0], c[1]) for c in backups.health())["Restore test"], "bad")

    def test_old_backups_are_rotated(self):
        import time

        for _ in range(3):
            backups.make_backup()
            time.sleep(1.1)  # names carry the second
        self.assertEqual(len(backups.backups()), 2)
