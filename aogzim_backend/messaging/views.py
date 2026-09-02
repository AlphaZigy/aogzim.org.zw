"""
The endpoint Twilio calls when someone replies on WhatsApp.

It records the message and answers with TwiML. Right now the answer is a fixed
acknowledgement; when there is something more to say, it is this function that
grows.
"""

import logging

from django.conf import settings
from django.http import HttpResponse, HttpResponseForbidden
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt

from .models import InboundMessage, OutboundMessage

logger = logging.getLogger(__name__)

REPLY = "Thank you for your message. God bless you."


def twiml(message):
    """A TwiML document with one reply in it."""
    from xml.sax.saxutils import escape

    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f"<Response><Message>{escape(message)}</Message></Response>"
    )


def signature_is_valid(request):
    """
    Checks Twilio actually sent this.

    The URL is public and unauthenticated, so without this anyone who finds it
    can fill the table with whatever they like. Twilio signs each request with
    the account's auth token; this verifies that signature against the exact
    URL Twilio used.
    """
    if not settings.TWILIO_VALIDATE_SIGNATURE:
        return True

    if not settings.TWILIO_AUTH_TOKEN:
        logger.error("Cannot validate the Twilio signature: no auth token is set.")
        return False

    try:
        from twilio.request_validator import RequestValidator
    except ImportError:
        logger.error("Cannot validate the Twilio signature: twilio is not installed.")
        return False

    validator = RequestValidator(settings.TWILIO_AUTH_TOKEN)

    # Behind Passenger the scheme and host Django sees may not be the ones
    # Twilio signed, so the public URL is used when it is configured.
    url = settings.TWILIO_WEBHOOK_URL or request.build_absolute_uri()

    return validator.validate(
        url,
        request.POST.dict(),
        request.headers.get("X-Twilio-Signature", ""),
    )


@method_decorator(csrf_exempt, name="dispatch")
class WhatsAppWebhook(View):
    """Twilio POSTs here; it has no CSRF token and never will."""

    def post(self, request):
        if not signature_is_valid(request):
            logger.warning("Rejected an unsigned WhatsApp webhook call.")
            return HttpResponseForbidden("Invalid signature.")

        message = InboundMessage.objects.create(
            from_number=request.POST.get("From", "").replace("whatsapp:", "").strip(),
            to_number=request.POST.get("To", "").replace("whatsapp:", "").strip(),
            body=request.POST.get("Body", "").strip(),
            message_sid=request.POST.get("MessageSid", "").strip(),
            profile_name=request.POST.get("ProfileName", "").strip()[:120],
        )
        logger.info("WhatsApp reply from %s recorded as %s", message.from_number, message.pk)

        return HttpResponse(twiml(REPLY), content_type="application/xml")

    def get(self, request):
        """
        So opening the URL in a browser says something useful.

        Twilio only ever POSTs; a GET here is a person checking the address is
        right, and a bare 405 does not tell them that it is.
        """
        return HttpResponse(
            "This endpoint receives WhatsApp messages from Twilio. "
            "Set it as the webhook for your WhatsApp sender, using POST.",
            content_type="text/plain",
            status=200,
        )


@method_decorator(csrf_exempt, name="dispatch")
class WhatsAppStatusWebhook(View):
    """
    Twilio reports what became of each message here.

    This is the only place a delivery failure shows up. `messages.create`
    returns `queued` and says nothing more; if the number is not on WhatsApp,
    or the 24-hour window is shut, the failure arrives minutes later as one of
    these callbacks and nowhere else.
    """

    def post(self, request):
        if not signature_is_valid(request):
            logger.warning("Rejected an unsigned WhatsApp status callback.")
            return HttpResponseForbidden("Invalid signature.")

        sid = request.POST.get("MessageSid", "").strip()
        status = request.POST.get("MessageStatus", "").strip()
        if not sid:
            return HttpResponse(status=204)

        updated = OutboundMessage.objects.filter(message_sid=sid).update(
            status=status or "unknown",
            error_code=request.POST.get("ErrorCode", "").strip(),
            error_message=request.POST.get("ErrorMessage", "").strip(),
        )
        if not updated:
            logger.info("Status callback for an unknown message %s (%s)", sid, status)
        elif status in {"failed", "undelivered"}:
            logger.warning(
                "WhatsApp %s to %s: %s (%s)",
                sid, request.POST.get("To"), status, request.POST.get("ErrorCode"),
            )

        return HttpResponse(status=204)
