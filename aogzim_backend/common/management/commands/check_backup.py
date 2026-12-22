"""
Proves the newest backup can be restored. Weekly, from cron:

    python manage.py check_backup            the newest backup
    python manage.py check_backup FILE       a particular one

Restores into a scratch SQLite database in a separate process, then compares
every table's row count and the audit log's last entry with the manifest made
at backup time. Exits non-zero if anything differs. See common/backups.py.
"""

import json

from django.core.management.base import BaseCommand, CommandError

from common.backups import check_backup, restored_facts


class Command(BaseCommand):
    help = "Test-restore the newest backup and check it matches what was backed up."

    def add_arguments(self, parser):
        parser.add_argument("file", nargs="?", help="A backup file; the newest if left out.")
        # Used by the check itself, inside the scratch database.
        parser.add_argument("--inside", action="store_true", help="(internal)")

    def handle(self, *args, **options):
        if options["inside"]:
            self.stdout.write(json.dumps(restored_facts()))
            return
        result = check_backup(options.get("file"))
        if not result["ok"]:
            raise CommandError(result.get("problem", "The restore test failed."))
        self.stdout.write(
            f"{result['file']} restored: {result['rows']:,} rows in {result['tables']} tables match, "
            "and the audit chain ends on the same entry."
        )
