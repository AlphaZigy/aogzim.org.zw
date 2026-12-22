"""
Checks the audit log's chain from the first entry to the last.

    python manage.py verify_audit
    python manage.py verify_audit --seal 1234:9f2c…     # check an emailed seal

Exits with status 1 when the chain is broken or the seal does not match, so a
cron job can alert on it.
"""

from django.core.management.base import BaseCommand, CommandError

from audit.chain import check_seal, verify


class Command(BaseCommand):
    help = "Check that no audit entry has been altered or removed."

    def add_arguments(self, parser):
        parser.add_argument(
            "--seal",
            action="append",
            default=[],
            metavar="SEQ:HASH",
            help="An emailed seal to compare against. May be given more than once.",
        )

    def handle(self, *args, **options):
        verdict = verify()
        if not verdict.ok:
            raise CommandError(verdict.sentence())
        self.stdout.write(self.style.SUCCESS(verdict.sentence()))

        for seal in options["seal"]:
            seq, _, hash_value = seal.partition(":")
            if not seq.isdigit() or not hash_value:
                raise CommandError(f"Not a seal: {seal!r}. Expected NUMBER:HASH.")
            ok, sentence = check_seal(int(seq), hash_value)
            if not ok:
                raise CommandError(sentence)
            self.stdout.write(self.style.SUCCESS(sentence))
