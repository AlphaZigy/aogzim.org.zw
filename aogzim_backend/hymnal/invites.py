"""
Inviting a tester the moment they sign up.

The old flow was: somebody fills in the form, a staff notification lands in a
mailbox, and an administrator remembers to open the admin and run an action.
In practice "remembers to" is doing all the work in that sentence, and a tester
who signed up on Friday evening hears nothing until Monday — by which time the
app they volunteered for is no longer on their mind.

So the invitation goes out on signup, to the email address and to WhatsApp,
without anybody being involved. The admin actions stay exactly as they were:
they are now the way to *re-send*, and the way to send to somebody the
automatic run deliberately skipped.

Three rules this enforces, all of them things the manual action already did:

**A non-Google address is not invited.** Google Play closed testing can only
add a Google account. Sending someone an opt-in link that cannot work for the
address they gave is worse than sending nothing, because they will click it,
be refused, and conclude the app is broken. They get the warning the form
already returns, and staff get told so a working address can be asked for.

**Nobody is invited twice.** Signing up again is somebody wondering whether the
first one worked, and the row is updated rather than duplicated — so the stamps
are what decide, not the request.

**A failure is per-channel.** The email going out and WhatsApp being
misconfigured are separate facts, recorded separately, and neither blocks the
other. What did not go out is left unstamped, which is precisely what
`send_pending_invitations` looks for.
"""

import logging

from django.utils import timezone

from .emails import send_invitations, send_whatsapp_invitations
from .models import TesterSignup

logger = logging.getLogger(__name__)


class Outcome:
    """What one attempt did, in a shape both the sweeper and tests can read."""

    def __init__(self):
        self.emailed = False
        self.messaged = False
        self.skipped = []
        self.failures = []

    @property
    def sent_anything(self):
        return self.emailed or self.messaged

    def __repr__(self):  # pragma: no cover - debugging only
        return (
            f"<Outcome emailed={self.emailed} messaged={self.messaged} "
            f"skipped={self.skipped} failures={self.failures}>"
        )


def invite(signup, *, resend=False):
    """
    Send this tester their invitation, and stamp what actually went out.

    `resend=True` means "ignore the stamps", and is for somebody who has
    deliberately asked to send again. It is emphatically *not* what the
    fifteen-minute sweep passes: that would re-email every tester whose
    WhatsApp had failed, once a quarter of an hour, for ever.

    Whether invitations are automatic at all is the caller's question, not
    this function's. An administrator pressing "send" has already decided.

    Returns an `Outcome`. Never raises: the caller is either a background
    thread, where an exception is invisible, or a management command sweeping
    a batch, where one bad row must not stop the rest.
    """
    outcome = Outcome()

    # --- email ----------------------------------------------------------
    if not signup.is_gmail:
        outcome.skipped.append("not a Google address, so Play cannot invite it")
    elif signup.invited_at and not resend:
        outcome.skipped.append("already emailed")
    else:
        sent, failures = send_invitations([signup])
        if sent:
            outcome.emailed = True
        for _row, reason in failures:
            outcome.failures.append(("email", reason))

    # --- WhatsApp -------------------------------------------------------
    if not signup.phone:
        outcome.skipped.append("no phone number given")
    elif signup.whatsapp_invited_at and not resend:
        outcome.skipped.append("already messaged")
    else:
        sent, failures = send_whatsapp_invitations([signup])
        if sent:
            outcome.messaged = True
        for _row, reason in failures:
            outcome.failures.append(("whatsapp", reason))

    _stamp(signup, outcome)
    return outcome


def _stamp(signup, outcome):
    """
    Record what went out, touching only the fields that changed.

    `update_fields` rather than a plain save: this runs on a background thread
    while the request that created the row may still be finishing, and writing
    the whole row back would undo anything it set in the meantime.
    """
    fields = []
    now = timezone.now()

    if outcome.emailed:
        signup.invited_at = now
        fields.append("invited_at")
    if outcome.messaged:
        signup.whatsapp_invited_at = now
        fields.append("whatsapp_invited_at")

    # "Invited" the moment either channel has actually delivered a message.
    # A tester who got the WhatsApp but not the email has still been invited,
    # and pretending otherwise leaves them in a queue nobody works.
    if outcome.sent_anything and signup.status == TesterSignup.Status.PENDING:
        signup.status = TesterSignup.Status.INVITED
        fields.append("status")

    if fields:
        signup.save(update_fields=fields)

    if outcome.failures:
        logger.warning(
            "Invitation to %s: %s",
            signup.email,
            "; ".join(f"{channel} — {reason}" for channel, reason in outcome.failures),
        )


def pending():
    """
    Everyone who should have an invitation and does not yet have one.

    Either stamp missing is enough to be in here: somebody whose email went out
    but whose WhatsApp failed still needs the second half, and `invite` will
    skip the half already done.
    """
    from django.db.models import Q

    return TesterSignup.objects.filter(is_gmail=True).filter(
        Q(invited_at__isnull=True)
        | (Q(whatsapp_invited_at__isnull=True) & ~Q(phone=""))
    )
