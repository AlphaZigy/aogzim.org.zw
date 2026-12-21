"""
The sign-in email.

Short, plain and unmistakably transactional. It carries no link — a 2FA code
that arrives as a clickable button is a phishing lesson taught by the church
itself, and the one habit worth building in the people who use this system is
that a code is typed into a page they opened, never into one they were sent to.
"""

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.utils.html import escape

from common.mail import message_id_for, reply_to_for, sender_for

PURPOSE = "security"


def code_email(user, code, minutes, request_ip=None):
    """Builds the message. Returns an EmailMultiAlternatives, unsent."""
    subject = f"{code} is your Mashava Ultra-REG sign-in code"
    name = user.get_short_name()

    lines = [
        f"Hello {name},",
        "",
        f"Your sign-in code is {code}",
        "",
        f"It expires in {minutes} minutes and can only be used once.",
        "",
        "If you did not just try to sign in, someone has your password. "
        "Change it, and tell the system administrator.",
        "",
        "Assemblies of God Zimbabwe",
    ]
    text = "\n".join(lines)

    html = f"""
<div style="font-family:Arial,Helvetica,sans-serif;font-size:15px;color:#233e4d;line-height:1.6">
  <p>Hello {escape(name)},</p>
  <p style="margin:24px 0">
    Your sign-in code is<br>
    <span style="display:inline-block;margin-top:8px;padding:12px 20px;background:#233e4d;
                 color:#ffffff;font-size:28px;letter-spacing:6px;font-weight:bold;
                 border-radius:6px">{escape(code)}</span>
  </p>
  <p>It expires in {minutes} minutes and can only be used once.</p>
  <p style="color:#6b7c88">
    If you did not just try to sign in, someone has your password. Change it,
    and tell the system administrator.
  </p>
  <p style="color:#6b7c88">Assemblies of God Zimbabwe</p>
</div>
""".strip()

    message = EmailMultiAlternatives(
        subject=subject,
        body=text,
        from_email=sender_for(PURPOSE),
        to=[user.email],
        reply_to=reply_to_for(PURPOSE),
        headers={"Message-ID": message_id_for(PURPOSE), "X-Auto-Response-Suppress": "All"},
    )
    message.attach_alternative(html, "text/html")
    return message


def invitation_email(invitation, link):
    """
    The invitation to join the portal. Returns an EmailMultiAlternatives, unsent.

    Unlike the sign-in code this has to carry a link — it is how a new
    organiser reaches a page they have never seen. It says who invited them and
    what for, so a recipient can tell a real invitation from a forged one, and
    it asks for no password or code: those are chosen on the page itself.
    """
    name = invitation.full_name.split()[0] if invitation.full_name.split() else ""
    inviter = invitation.invited_by.get_full_name() if invitation.invited_by else "The events team"
    days = getattr(settings, "INVITATION_DAYS", 7)

    what = []
    if invitation.event and invitation.event_role:
        what.append(f"{invitation.event_role.name} on {invitation.event.name}")
    what.extend(role.name for role in invitation.system_roles.all())
    purpose = f" as {' and '.join(what)}" if what else ""

    subject = "You are invited to the AOG Zimbabwe events portal"
    lines = [
        f"Hello {name},",
        "",
        f"{inviter} has invited you to the Assemblies of God Zimbabwe events "
        f"portal{purpose}.",
        "",
        "Open this link to choose your password and finish setting up your account:",
        "",
        link,
        "",
        f"The link works once and expires in {days} days.",
        "",
        "If you were not expecting this, ignore it — nothing happens until the "
        "link is used.",
        "",
        "Assemblies of God Zimbabwe",
    ]
    text = "\n".join(lines)

    html = f"""
<div style="font-family:Arial,Helvetica,sans-serif;font-size:15px;color:#233e4d;line-height:1.6">
  <p>Hello {escape(name)},</p>
  <p>{escape(inviter)} has invited you to the Assemblies of God Zimbabwe events
     portal{escape(purpose)}.</p>
  <p style="margin:28px 0">
    <a href="{escape(link)}" style="display:inline-block;padding:12px 24px;background:#fe862a;
       color:#ffffff;font-weight:bold;text-decoration:none;border-radius:6px">
      Set up my account
    </a>
  </p>
  <p style="color:#6b7c88;font-size:13px">Or paste this address into your browser:<br>
     {escape(link)}</p>
  <p>The link works once and expires in {days} days.</p>
  <p style="color:#6b7c88">
    If you were not expecting this, ignore it — nothing happens until the link is used.
  </p>
  <p style="color:#6b7c88">Assemblies of God Zimbabwe</p>
</div>
""".strip()

    message = EmailMultiAlternatives(
        subject=subject,
        body=text,
        from_email=sender_for(PURPOSE),
        to=[invitation.email],
        reply_to=reply_to_for(PURPOSE),
        headers={"Message-ID": message_id_for(PURPOSE), "X-Auto-Response-Suppress": "All"},
    )
    message.attach_alternative(html, "text/html")
    return message


def send_code(user, code, request_ip=None):
    """
    Sends the code. Returns True if the mail server accepted it.

    A failure here is reported to the caller rather than swallowed: a sign-in
    that says "check your email" when no email was sent leaves the person
    waiting for something that will never arrive.
    """
    minutes = getattr(settings, "TWO_FACTOR_CODE_MINUTES", 10)
    message = code_email(user, code, minutes, request_ip)
    return message.send(fail_silently=False) > 0
