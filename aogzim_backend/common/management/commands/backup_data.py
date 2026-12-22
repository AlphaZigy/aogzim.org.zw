"""
A checksummed backup of every record, into BACKUP_DIR. Daily, from cron:

    python manage.py backup_data

See common/backups.py. Copy BACKUP_DIR off the server as well.
"""

from django.core.management.base import BaseCommand, CommandError

from common.backups import make_backup


class Command(BaseCommand):
    help = "Back up every record to BACKUP_DIR, with a checksum and row counts."

    def handle(self, *args, **options):
        try:
            manifest = make_backup()
        except Exception as error:  # noqa: BLE001 - reported, then failed loudly for cron
            raise CommandError(f"The backup failed: {error}") from error
        rows = sum(manifest["counts"].values())
        self.stdout.write(
            f"Backed up {rows:,} rows to {manifest['file']} "
            f"({manifest['bytes'] / 1024**2:.1f} MB, sha256 {manifest['sha256'][:12]}…)."
        )
        if not manifest["audit"]["ok"]:
            self.stderr.write("Warning: the audit chain did not check out when this backup was made.")
