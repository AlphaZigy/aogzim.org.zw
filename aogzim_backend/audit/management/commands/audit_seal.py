"""
Sends the audit log's seal off the server. Run daily from cron:

    python manage.py audit_seal

The seal is the number and hash of the latest entry. The people in
AUDIT_SEAL_EMAILS keep it in their inbox; if the log is ever rebuilt — which
only someone holding the chain key could do — the hash stored for that entry
changes, and `verify_audit --seal NUMBER:HASH` shows the copy no longer
matches. The seal is also written into the log itself, so the record shows
each one was sent.

A broken chain is reported in the same email, in its subject line, rather
than quietly skipped: the people receiving it are the ones who need to know.
"""

from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import BaseCommand
from django.utils import timezone

from audit.chain import verify
from audit.record import record


class Command(BaseCommand):
    help = "Email the audit log's latest number and hash to the seal recipients."

    def handle(self, *args, **options):
        verdict = verify()
        today = timezone.localdate()

        if verdict.ok:
            sealed = record(
                "audit.seal",
                f"Audit log sealed at entry #{verdict.head_seq}.",
                changes={"seq": verdict.head_seq, "hash": verdict.head_hash},
            )
            # The seal entry is itself the newest entry now; send its hash, so
            # the email also vouches for the act of sealing.
            seq = sealed.seq if sealed else verdict.head_seq
            hash_value = sealed.hash if sealed else verdict.head_hash
            subject = f"Mashava Ultra audit seal {today:%d %b %Y}: entry #{seq}"
            body = (
                "This is the daily seal of the Mashava Ultra audit log, the record of\n"
                "every change made in the system. Please keep this email: it is the\n"
                "proof, later, that the record was not rewritten.\n\n"
                f"Entries checked: {verdict.checked:,}, all intact.\n"
                f"Seal: {seq}:{hash_value}\n\n"
                "Nothing needs doing. If anyone ever doubts the record, the developer\n"
                "checks it against this seal with:\n"
                f"    python manage.py verify_audit --seal {seq}:{hash_value}\n"
            )
        else:
            record("audit.broken", f"Audit log check failed. {verdict.sentence()}")
            subject = f"WARNING: Mashava Ultra audit log check failed {today:%d %b %Y}"
            body = (
                "The daily check of the Mashava Ultra audit log found a problem:\n\n"
                f"    {verdict.sentence()}\n\n"
                "That means a record of a change was altered or removed after it was\n"
                "written. Keep this email and your earlier seal emails, and raise it\n"
                "with the events team and the developer.\n"
            )

        recipients = list(settings.AUDIT_SEAL_EMAILS)
        if recipients:
            send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, recipients)
            self.stdout.write(f"Sent to {len(recipients)}: {subject}")
        else:
            self.stdout.write(f"AUDIT_SEAL_EMAILS is empty; not sent. {subject}")

        if not verdict.ok:
            self.stderr.write(verdict.sentence())
            raise SystemExit(1)
