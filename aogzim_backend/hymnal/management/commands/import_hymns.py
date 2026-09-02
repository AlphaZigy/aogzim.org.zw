"""
Mirrors the hymnal app's built content into this database.

The hymns app owns the hymn text. Its `scripts/parse-verses.mjs` is the only
parser, it is tested, and CI fails the build if a single character of hymn text
would be lost. Re-implementing that split in Python would create a second
source of truth that could silently disagree — so instead this reads the
SQLite database that `npm run content:build` already produces.

The app itself remains entirely offline: it never calls this server. This copy
exists only so the website can show people the hymns they want to correct.

    python manage.py import_hymns
    python manage.py import_hymns --db /path/to/hymnal.db --dry-run
"""

import sqlite3
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from common.console import use_utf8
from hymnal.models import Hymn, Verse


class Command(BaseCommand):
    help = "Import hymns and verses from the hymnal app's built hymnal.db"

    def add_arguments(self, parser):
        parser.add_argument(
            "--db",
            default=settings.HYMNAL_DB_PATH,
            help="Path to hymnal.db (default: settings.HYMNAL_DB_PATH)",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report what would change without writing anything.",
        )

    def handle(self, *args, **options):
        use_utf8(self.stdout, self.stderr)
        self.verbosity = options["verbosity"]

        path = Path(options["db"]).resolve()
        if not path.exists():
            raise CommandError(
                f"No hymnal database at {path}.\n"
                "Run `npm run content:build` in the hymns app first, or pass --db."
            )

        source = self.read_source(path)
        if not source["songs"]:
            raise CommandError(f"{path} contains no songs — is it a built hymnal.db?")

        self.say(
            f"Reading {path}\n"
            f"  content version  {source['version'] or 'unknown'}\n"
            f"  songs            {len(source['songs'])}\n"
            f"  verses           {sum(len(v) for v in source['verses'].values())}"
        )

        with transaction.atomic():
            report = self.sync(source)
            if options["dry_run"]:
                transaction.set_rollback(True)

        self.report(report, dry_run=options["dry_run"])

    def say(self, message):
        """Writes unless the caller asked for silence (tests, cron)."""
        if self.verbosity:
            self.stdout.write(message)

    # ------------------------------------------------------------ read ----

    def read_source(self, path):
        """Everything needed from hymnal.db, read-only and FTS-free."""
        # mode=ro so a half-finished build cannot be modified by this command,
        # and immutable is deliberately not used: the file may be rebuilt.
        connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        connection.row_factory = sqlite3.Row
        try:
            songs = [
                dict(row)
                for row in connection.execute(
                    "SELECT id, collection, number, number_sort, title, language FROM songs"
                )
            ]
            verses = {}
            for row in connection.execute(
                "SELECT song_id, ordinal, kind, label, body FROM verses ORDER BY song_id, ordinal"
            ):
                verses.setdefault(row["song_id"], []).append(dict(row))

            version = None
            try:
                found = connection.execute(
                    "SELECT value FROM meta WHERE key = 'content_version'"
                ).fetchone()
                version = found["value"] if found else None
            except sqlite3.DatabaseError:
                pass
        finally:
            connection.close()

        return {"songs": songs, "verses": verses, "version": version}

    # ------------------------------------------------------------ sync ----

    def sync(self, source):
        report = {"added": [], "changed": [], "removed": [], "unchanged": 0, "verses": 0}

        existing = {hymn.song_id: hymn for hymn in Hymn.objects.all()}
        existing_verses = {}
        for verse in Verse.objects.all():
            existing_verses.setdefault(verse.hymn_id, {})[verse.ordinal] = verse

        seen = set()

        for row in source["songs"]:
            song_id = row["id"]
            seen.add(song_id)
            verses = source["verses"].get(song_id, [])
            report["verses"] += len(verses)

            hymn = existing.get(song_id)
            fields = {
                "collection": row["collection"],
                "number": row["number"],
                "number_sort": row["number_sort"],
                "title": row["title"],
                "language": row["language"],
            }

            if hymn is None:
                Hymn.objects.create(song_id=song_id, **fields)
                self.write_verses(song_id, verses)
                report["added"].append(f"{row['number']}. {row['title']}")
                continue

            hymn_changed = any(getattr(hymn, key) != value for key, value in fields.items())
            if hymn_changed:
                for key, value in fields.items():
                    setattr(hymn, key, value)
                hymn.save()

            verses_changed = self.verses_differ(existing_verses.get(song_id, {}), verses)
            if verses_changed:
                # Replaced wholesale rather than patched: verse ordinals shift
                # when a verse is inserted, and a partial update would leave the
                # tail of the hymn attributed to the wrong numbers.
                Verse.objects.filter(hymn_id=song_id).delete()
                self.write_verses(song_id, verses)

            if hymn_changed or verses_changed:
                what = " and ".join(
                    filter(None, ["details" if hymn_changed else "", "verses" if verses_changed else ""])
                )
                report["changed"].append(f"{row['number']}. {row['title']} ({what})")
            else:
                report["unchanged"] += 1

        gone = set(existing) - seen
        if gone:
            for song_id in sorted(gone):
                report["removed"].append(f"{existing[song_id].number}. {existing[song_id].title}")
            Hymn.objects.filter(song_id__in=gone).delete()

        return report

    def write_verses(self, song_id, verses):
        Verse.objects.bulk_create(
            Verse(
                hymn_id=song_id,
                ordinal=verse["ordinal"],
                kind=verse["kind"],
                label=verse["label"] or "",
                body=verse["body"],
            )
            for verse in verses
        )

    def verses_differ(self, current, incoming):
        if len(current) != len(incoming):
            return True
        for verse in incoming:
            mine = current.get(verse["ordinal"])
            if mine is None:
                return True
            if (
                mine.kind != verse["kind"]
                or mine.label != (verse["label"] or "")
                or mine.body != verse["body"]
            ):
                return True
        return False

    # ---------------------------------------------------------- report ----

    def report(self, report, dry_run):
        style = self.style

        def listing(label, items, styler):
            if not items:
                return
            self.say(styler(f"\n  {label} ({len(items)})"))
            for item in items[:15]:
                self.say(f"    - {item}")
            if len(items) > 15:
                self.say(f"    ... and {len(items) - 15} more")

        listing("Added", report["added"], style.SUCCESS)
        listing("Changed", report["changed"], style.WARNING)
        listing("Removed", report["removed"], style.ERROR)

        total = len(report["added"]) + len(report["changed"]) + len(report["removed"])
        summary = (
            f"\n{'Would import' if dry_run else 'Imported'}: "
            f"{report['unchanged']} unchanged, {len(report['added'])} added, "
            f"{len(report['changed'])} changed, {len(report['removed'])} removed "
            f"({report['verses']} verses)"
        )
        self.say(style.SUCCESS(summary) if total == 0 else style.WARNING(summary))

        if dry_run:
            self.say(style.NOTICE("Dry run — nothing was written."))

        pending = report["changed"]
        if pending and not dry_run:
            self.say(
                style.NOTICE(
                    "\nHymn text changed. Corrections still pending against those hymns keep\n"
                    "the wording their submitter saw, so review them against the new text."
                )
            )
