"""
Prints the approved corrections as text to paste into the hymns app.

Deliberately not automated. `content/source/HymnsData.ts` is hand-authored
TypeScript — string concatenation, superscript verse markers, tab indentation
used as layout — and a script that rewrote it would eventually mangle a hymn
in a way the build could not catch. A human pasting a verse cannot.

    python manage.py export_corrections
    python manage.py export_corrections --hymn 60
    python manage.py export_corrections --out corrections.md

The workflow this fits into:
  1. Approve corrections in the admin.
  2. Run this, paste each block into content/source/HymnsData.ts.
  3. `npm run content:build` in the hymns app — it refuses anything unparseable.
  4. `python manage.py import_hymns` here, to mirror the new text.
  5. Back in the admin, mark those corrections "applied".
"""

from pathlib import Path

from django.core.management.base import BaseCommand

from common.console import use_utf8
from hymnal.models import Correction

RULE = "-" * 72


class Command(BaseCommand):
    help = "Print approved-but-unapplied hymn corrections as paste-ready text"

    def add_arguments(self, parser):
        parser.add_argument("--hymn", help="Limit to one hymn number.")
        parser.add_argument(
            "--status",
            default=Correction.Status.APPROVED,
            choices=[choice for choice, _ in Correction.Status.choices],
            help="Which corrections to export (default: approved).",
        )
        parser.add_argument("--out", help="Write to this file instead of the terminal.")

    def handle(self, *args, **options):
        use_utf8(self.stdout, self.stderr)

        corrections = (
            Correction.objects.filter(status=options["status"])
            .select_related("hymn", "verse")
            .order_by("hymn__number_sort", "verse__ordinal", "created_at")
        )
        if options["hymn"]:
            corrections = corrections.filter(hymn__number=options["hymn"])

        if not corrections:
            self.stdout.write(self.style.SUCCESS("Nothing to apply — no corrections in that state."))
            return

        report = self.render(corrections, options["status"])

        if options["out"]:
            path = Path(options["out"])
            path.write_text(report, encoding="utf-8")
            self.stdout.write(self.style.SUCCESS(f"Wrote {len(corrections)} correction(s) to {path}"))
        else:
            self.stdout.write(report)

    def render(self, corrections, status):
        lines = [
            f"{len(corrections)} {status} correction(s) to apply to content/source/HymnsData.ts",
            "",
            "For each block: find the hymn, replace the verse shown under 'NOW' with the",
            "text under 'PASTE', keeping the file's existing indentation style. Then run",
            "`npm run content:build` — it will refuse anything it cannot parse.",
            "",
        ]

        current_hymn = None
        for correction in corrections:
            if correction.hymn_id != current_hymn:
                current_hymn = correction.hymn_id
                lines += [RULE, f"HYMN {correction.hymn.number} — {correction.hymn.title}", RULE, ""]

            where = (
                f"{correction.verse.kind} {correction.verse.label or correction.verse.ordinal}"
                f" (ordinal {correction.verse.ordinal})"
                if correction.verse
                else "the hymn as a whole"
            )
            lines += [
                f"  #{correction.pk} · {correction.get_kind_display()} · {where}",
                f"  from {correction.submitter_name}"
                + (f" <{correction.submitter_email}>" if correction.submitter_email else "")
                + f" on {correction.created_at:%Y-%m-%d}",
                "",
            ]

            if correction.note.strip():
                lines += ["  NOTE"]
                lines += [f"    {line}" for line in correction.note.strip().splitlines()]
                lines += [""]

            if correction.original_body.strip():
                lines += ["  NOW"]
                lines += [f"    {line}" for line in correction.original_body.splitlines()]
                lines += [""]

            if correction.changes_text:
                lines += ["  PASTE"]
                lines += [f"    {line}" for line in correction.proposed_body.strip().splitlines()]
                lines += [""]
            elif not correction.note.strip():
                lines += ["  (no replacement text supplied)", ""]

        lines += [
            RULE,
            "Once pasted and rebuilt:",
            "  cd ../aog_hymns && npm run content:build",
            "  cd ../aogzim_backend && python manage.py import_hymns",
            "then mark these corrections 'applied' in the admin.",
            "",
        ]
        return "\n".join(lines)
