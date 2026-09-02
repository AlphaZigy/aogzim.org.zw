"""
The tester invitation email.

Kept out of admin.py so it can be tested directly and reused from a management
command later, and so the admin action stays about the interaction rather than
about MIME.
"""

import logging

from django.conf import settings
from django.core.mail import EmailMultiAlternatives, get_connection
from django.template.loader import render_to_string

from common.mail import bulk_headers, reply_to_for, sender_for

logger = logging.getLogger(__name__)

PURPOSE = "invitation"

SUBJECT = "You are invited to test the AOG Hymns App"


def tester_name(signup):
    """
    The name to open the letter with.

    First name only — "Dear Tendai" rather than "Dear Tendai Moyo", which reads
    like a bank. Falls back to "Tester" rather than printing an empty greeting
    if the name field somehow holds nothing useful.
    """
    first = (signup.full_name or "").strip().split(" ")[0]
    return first if first else "Tester"


def invitation_context(signup):
    return {
        "signup": signup,
        "tester_name": tester_name(signup),
        "play_url": settings.PLAY_TESTING_URL,
        "site_url": settings.SITE_URL,
        "site_url_label": settings.SITE_URL.split("//")[-1],
    }


def render_invitation(signup):
    """The two halves of the message, for sending or for previewing."""
    context = invitation_context(signup)
    return (
        render_to_string("hymnal/email/tester_invitation.txt", context),
        render_to_string("hymnal/email/tester_invitation.html", context),
    )


def build_invitation(signup, connection=None):
    text, html = render_invitation(signup)

    message = EmailMultiAlternatives(
        subject=SUBJECT,
        body=text,
        # Support handles "how do I install this?", so the invitation comes
        # from there rather than from a general-purpose mailbox.
        from_email=sender_for(PURPOSE),
        to=[signup.email],
        reply_to=reply_to_for(PURPOSE),
        # A Message-ID on the sending domain, and a way to opt out. Both are
        # things a filter looks for and neither is set by default.
        headers=bulk_headers(PURPOSE),
        connection=connection,
    )
    message.attach_alternative(html, "text/html")
    return message


def send_invitations(signups):
    """
    Sends to each tester over one SMTP connection.

    One connection rather than one per message: opening a fresh TLS session for
    every recipient is what turns "invite forty people" into a request that
    times out on shared hosting.

    A failure is per-recipient. One bad address must not stop the rest, and the
    ones that did not go out must not be marked as invited — so this returns
    them and leaves the decision to the caller.

    Returns (sent, failures) where failures is a list of (signup, reason).
    """
    signups = list(signups)
    if not signups:
        return [], []

    sent, failures = [], []

    try:
        connection = get_connection()
        connection.open()
    except Exception as error:  # noqa: BLE001 - reported to the admin, not raised
        logger.exception("Could not open a mail connection")
        return [], [(signup, str(error)) for signup in signups]

    try:
        for signup in signups:
            try:
                build_invitation(signup, connection=connection).send(fail_silently=False)
            except Exception as error:  # noqa: BLE001 - one bad address, not a broken run
                logger.exception("Invitation to %s failed", signup.email)
                failures.append((signup, str(error)))
            else:
                sent.append(signup)
    finally:
        try:
            connection.close()
        except Exception:  # noqa: BLE001 - nothing useful to do while closing
            logger.debug("Closing the mail connection failed", exc_info=True)

    return sent, failures


# ------------------------------------------------------------- WhatsApp ----


def render_whatsapp_invitation(signup):
    """The message body, as plain text — no markdown, no formatting."""
    return render_to_string(
        "hymnal/whatsapp/tester_invitation.txt", invitation_context(signup)
    ).strip()


def whatsapp_variables(signup):
    """
    Fills the template's placeholders, per TWILIO_CONTENT_VARIABLES.

    WhatsApp templates are positional — {{1}}, {{2}} — and which positions
    exist depends on how the template was written. A Text template carries the
    link in its body and needs both; a Card carries it in a button and needs
    only the name. Returns None when the template takes no variables at all.
    """
    import json

    try:
        mapping = json.loads(settings.TWILIO_CONTENT_VARIABLES or "{}")
    except ValueError:
        logger.error(
            "TWILIO_CONTENT_VARIABLES is not valid JSON: %r", settings.TWILIO_CONTENT_VARIABLES
        )
        mapping = {}

    available = {
        "name": tester_name(signup),
        "full_name": signup.full_name,
        "play_url": settings.PLAY_TESTING_URL,
        "site_url": settings.SITE_URL,
        "email": signup.email,
    }

    values = {}
    for position, field in mapping.items():
        if field not in available:
            logger.error(
                "TWILIO_CONTENT_VARIABLES asks for %r, which is not one of %s",
                field, ", ".join(sorted(available)),
            )
            continue
        values[str(position)] = available[field]

    return json.dumps(values) if values else None


def send_whatsapp_invitations(signups):
    """
    Sends the invitation over WhatsApp, one recipient at a time.

    Mirrors send_invitations: a failure belongs to one recipient, is reported
    with Twilio's own reason, and never marks that person as invited.

    Returns (sent, failures) where failures is a list of (signup, reason).
    """
    from messaging.whatsapp import WhatsAppNotConfigured, describe_error, send_whatsapp

    signups = list(signups)
    if not signups:
        return [], []

    sent, failures = [], []
    for signup in signups:
        try:
            send_whatsapp(
                signup.phone,
                render_whatsapp_invitation(signup),
                content_variables=whatsapp_variables(signup),
                purpose="tester-invitation",
            )
        except WhatsAppNotConfigured as error:
            # Not per-recipient: nothing will work until this is fixed, so say
            # it once against everyone rather than repeating it per person.
            return [], [(s, str(error)) for s in signups]
        except Exception as error:  # noqa: BLE001 - reported, not raised
            logger.exception("WhatsApp invitation to %s failed", signup.phone)
            failures.append((signup, describe_error(error)))
        else:
            sent.append(signup)

    return sent, failures
