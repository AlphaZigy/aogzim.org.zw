"""
Which address a message goes out as.

A single sending address means a tester replying "how do I install this?" lands
in the same inbox as a contact-form notice. Addressing by purpose lets each
kind of message come from — and be replied to at — the mailbox that handles it.

Every purpose falls back to DEFAULT_FROM_EMAIL, so an unset one is a missing
preference rather than a broken send.
"""

from email.utils import make_msgid

from django.conf import settings


def sender_for(purpose):
    """The From address for a kind of message: 'invitation', 'notification'…"""
    return settings.EMAIL_SENDERS.get(purpose) or settings.DEFAULT_FROM_EMAIL


def reply_to_for(purpose):
    """
    The Reply-To, as a list for EmailMessage, or None.

    Only worth setting when it differs from the sender — a Reply-To identical
    to From is noise that some clients surface to the reader.
    """
    address = settings.EMAIL_REPLY_TO.get(purpose) or ""
    if not address or address == sender_for(purpose):
        return None
    return [address]


# --------------------------------------------------------- deliverability ---


def address_of(sender):
    """The bare address out of "Name <a@b.c>"."""
    return sender.split("<")[-1].rstrip(">").strip()


def domain_of(purpose):
    """The sending domain, used to keep the Message-ID aligned with From."""
    _, _, domain = address_of(sender_for(purpose)).partition("@")
    return domain or "aogzim.org.zw"


def message_id_for(purpose):
    """
    A Message-ID on the sending domain.

    Django builds this from the machine's own hostname, which on shared hosting
    is something like `server47.hostprovider.com` — a domain with no relation
    to the From address. Filters read that mismatch as a signal, so the id is
    set explicitly instead.
    """
    return make_msgid(domain=domain_of(purpose))


def bulk_headers(purpose):
    """
    Headers that tell a mail provider this is a list it can leave alone.

    Gmail looks for a way to unsubscribe on anything list-shaped and treats its
    absence as a mark against the sender. `List-Unsubscribe-Post` is
    deliberately not set: one-click unsubscribe requires an HTTPS endpoint, and
    claiming it with only a mailto: makes the message worse, not better.
    """
    contact = settings.EMAIL_REPLY_TO.get(purpose) or address_of(sender_for(purpose))
    return {
        "Message-ID": message_id_for(purpose),
        "List-Unsubscribe": f"<mailto:{contact}?subject=Unsubscribe>",
    }
