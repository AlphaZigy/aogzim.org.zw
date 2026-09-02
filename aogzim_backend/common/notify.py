import logging

from django.conf import settings
from django.core.mail import send_mail

from common.mail import sender_for

logger = logging.getLogger(__name__)


def notify_staff(subject, body):
    """
    Tells the office that something arrived.

    Never raises: a mail server that is down must not turn a successful
    submission into a 500 for the person who just filled in the form.
    """
    if not settings.NOTIFY_EMAILS:
        return

    try:
        send_mail(
            subject=f"[aogzim.org.zw] {subject}",
            message=body,
            from_email=sender_for("notification"),
            recipient_list=list(settings.NOTIFY_EMAILS),
            fail_silently=False,
        )
    except Exception:
        logger.exception("Could not send the staff notification: %s", subject)
