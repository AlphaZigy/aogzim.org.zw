"""
Sending WhatsApp messages through Twilio.

Kept separate from the hymnal app: the transport is not a hymnal concern, and
this is where anything else the church sends over WhatsApp will live.

A note that will save an afternoon: WhatsApp does not let a business message
someone whenever it likes. Outside a 24-hour window opened by *them* messaging
*you*, only a template pre-approved by Meta may be sent. A freeform invitation
to someone who has never written to you is rejected — Twilio error 63016. So:

  * On the Twilio sandbox, a tester must first send the sandbox join code.
  * In production you need an approved content template; set TWILIO_CONTENT_SID
    and the text below is replaced by that template.

`send_whatsapp` reports Twilio's own error, code and all, rather than a generic
failure, because the code is what tells you which of those two you have hit.
"""

import logging

from django.conf import settings

logger = logging.getLogger(__name__)


class WhatsAppNotConfigured(RuntimeError):
    """Raised when credentials are missing, so callers can say so plainly."""


def is_configured():
    return bool(
        settings.TWILIO_ACCOUNT_SID
        and settings.TWILIO_AUTH_TOKEN
        and settings.TWILIO_WHATSAPP_FROM
    )


def _client():
    # Imported here rather than at module load: a missing package should be a
    # clear error when someone sends, not a crash that takes the whole site
    # down at start-up.
    try:
        from twilio.rest import Client
    except ImportError as error:  # pragma: no cover - depends on the install
        raise WhatsAppNotConfigured(
            "The twilio package is not installed. Run: pip install -r requirements.txt"
        ) from error

    if not is_configured():
        raise WhatsAppNotConfigured(
            "Twilio is not configured. Set TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN "
            "and TWILIO_WHATSAPP_FROM in .env, then restart the app."
        )

    return Client(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN)


def to_whatsapp(number):
    """`+263771234567` → `whatsapp:+263771234567`, idempotently."""
    number = (number or "").strip()
    if not number:
        raise ValueError("No phone number.")
    return number if number.startswith("whatsapp:") else f"whatsapp:{number}"


def send_whatsapp(to_number, body, content_sid=None, content_variables=None, purpose=""):
    """
    Hands one message to Twilio and returns its SID.

    This is acceptance, not delivery: Twilio answers immediately with status
    `queued` and the outcome arrives later. The row written here, and the
    status callback that updates it, are how that outcome becomes visible.

    Raises WhatsAppNotConfigured, ValueError for a missing number, or Twilio's
    own TwilioRestException — whose `code` identifies the problem exactly.
    """
    from .models import OutboundMessage

    client = _client()

    payload = {
        "from_": settings.TWILIO_WHATSAPP_FROM,
        "to": to_whatsapp(to_number),
    }

    # Ask Twilio to tell us what happened, rather than assuming it worked.
    if settings.TWILIO_STATUS_CALLBACK_URL:
        payload["status_callback"] = settings.TWILIO_STATUS_CALLBACK_URL

    # An approved template, when there is one, otherwise freeform text.
    sid = content_sid or settings.TWILIO_CONTENT_SID
    if sid:
        payload["content_sid"] = sid
        if content_variables:
            payload["content_variables"] = content_variables
    else:
        payload["body"] = body

    message = client.messages.create(**payload)
    logger.info("WhatsApp %s queued to %s", message.sid, to_number)

    OutboundMessage.objects.update_or_create(
        message_sid=message.sid,
        defaults={
            "to_number": to_whatsapp(to_number).replace("whatsapp:", ""),
            "body": body if not sid else f"(template {sid})",
            "status": getattr(message, "status", "queued") or "queued",
            "purpose": purpose,
        },
    )
    return message.sid


def describe_error(error):
    """
    Turns a Twilio exception into something worth showing an administrator.

    The two codes that actually come up are worth naming: everything else is
    reported as Twilio phrased it.
    """
    code = getattr(error, "code", None)
    detail = getattr(error, "msg", None) or str(error)

    if code == 63016:  # noqa: PLR2004 - Twilio's code, not a magic number
        return (
            "WhatsApp refused a freeform message to someone who has not messaged "
            "us in the last 24 hours. Either have them message the sandbox first, "
            "or set TWILIO_CONTENT_SID to an approved template. (63016)"
        )
    if code == 21211:
        return f"Twilio does not recognise that number as valid. ({code})"
    if code == 63007:
        return (
            "The TWILIO_WHATSAPP_FROM number is not a WhatsApp sender on this "
            "account — check it is the sandbox number or your approved sender. (63007)"
        )
    return f"{detail}{f' ({code})' if code else ''}"


def variable_mismatch(template_positions, configured_positions):
    """
    Compares what a template declares against what this project would send.

    A mismatch is Twilio error 63015, and it only shows up at send time — by
    which point the admin has already said the message went out. Returns a
    sentence describing the problem, or None when the two agree.
    """
    template = {str(p) for p in template_positions or []}
    configured = {str(p) for p in configured_positions or []}

    if template == configured:
        return None

    missing = sorted(template - configured, key=lambda p: (len(p), p))
    extra = sorted(configured - template, key=lambda p: (len(p), p))

    parts = []
    if extra:
        parts.append(
            f"sends {{{{{'}}, {{'.join(extra)}}}}} which the template does not have"
        )
    if missing:
        parts.append(
            f"does not send {{{{{'}}, {{'.join(missing)}}}}} which the template expects"
        )
    return "This project " + " and ".join(parts) + "."
