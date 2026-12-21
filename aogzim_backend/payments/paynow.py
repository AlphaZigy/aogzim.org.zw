"""
Paynow, spoken directly.

The official SDK is a thin wrapper over three form posts and a hash, and this
is that — no dependency to keep current on a host where `pip install` is a
minor event, and every byte that goes over the wire is visible here.

**The hash is the whole protocol.** Every message in both directions carries a
`hash` field: the concatenation of every other field's *value*, in order, with
the integration key appended, SHA-512, upper-case hex. It authenticates the
message. A callback whose hash does not verify is not from Paynow, and is
treated as if it never arrived — section 9.2: the backend confirms a
registration only after independently verifying the gateway's callback.

What is *not* verifiable without live credentials is Paynow's own behaviour.
This module is written to the published interface; `manage.py paynowtest`
exercises it against the real service, and until that has been run against
production credentials the integration should be treated as unproven.
"""

import hashlib
import logging
from urllib.parse import parse_qsl, urlencode

from django.conf import settings

logger = logging.getLogger(__name__)

INITIATE_URL = "https://www.paynow.co.zw/interface/initiatetransaction"

# Paynow reports several states. These three all mean the money is ours: a
# transaction moves to "Awaiting Delivery" and then "Delivered" for merchants
# who ship goods, and neither is a reason to leave a registration pending.
PAID = {"paid", "awaiting delivery", "delivered"}
FAILED = {"cancelled", "failed", "disputed"}
REFUNDED = {"refunded"}

# Not final. Paynow sends these while a mobile-money prompt is still on the
# member's handset, and treating one as a failure would cancel a payment that
# is about to succeed.
PENDING = {"created", "sent", "pending"}

TIMEOUT = 20


class PaynowError(RuntimeError):
    """Paynow refused, or answered with something that is not a transaction."""


def is_configured():
    return bool(settings.PAYNOW_INTEGRATION_ID and settings.PAYNOW_INTEGRATION_KEY)


def sign(fields, key=None):
    """
    The hash Paynow expects, over the values of `fields` in order.

    Order matters and dictionaries preserve insertion order in Python, which
    is why every caller here builds the dictionary in the documented sequence
    rather than passing an arbitrary mapping.
    """
    key = key or settings.PAYNOW_INTEGRATION_KEY
    joined = "".join(str(value) for name, value in fields.items() if name.lower() != "hash")
    return hashlib.sha512((joined + key).encode("utf-8")).hexdigest().upper()


def verify(fields, key=None):
    """
    Whether a message really came from Paynow.

    Compared with `secrets.compare_digest` rather than `==`: the comparison is
    against a value an attacker supplies and can vary, which is the textbook
    shape for a timing oracle. It costs nothing to do properly.
    """
    import secrets

    given = str(fields.get("hash") or fields.get("Hash") or "")
    if not given:
        return False
    return secrets.compare_digest(given.upper(), sign(fields, key))


def parse(body):
    """
    Paynow answers with a URL-encoded query string, not JSON.

    Keys come back in mixed case depending on the endpoint, so they are lowered
    here and every caller reads lower-case names.
    """
    return {name.lower(): value for name, value in parse_qsl(body, keep_blank_values=True)}


def initiate(*, reference, amount, email, description, return_url=None, result_url=None):
    """
    Starts a transaction and returns `(browser_url, poll_url, raw)`.

    `browser_url` is where the member is sent to pay. `poll_url` is how the
    server asks Paynow what became of it — the answer to "the browser closed
    after paying", which section 9.5 requires this to survive.
    """
    if not is_configured():
        raise PaynowError(
            "Paynow is not configured. Set PAYNOW_INTEGRATION_ID and "
            "PAYNOW_INTEGRATION_KEY in .env, then restart the app."
        )

    # Built in this exact order: the hash is over the values in sequence.
    fields = {
        "id": settings.PAYNOW_INTEGRATION_ID,
        "reference": reference,
        "amount": f"{amount:.2f}",
        "additionalinfo": description[:255],
        "returnurl": return_url or settings.PAYNOW_RETURN_URL,
        "resulturl": result_url or settings.PAYNOW_RESULT_URL,
        "authemail": email or "",
        "status": "Message",
    }
    fields["hash"] = sign(fields)

    answer = parse(_post(INITIATE_URL, fields))

    if answer.get("status", "").lower() != "ok":
        raise PaynowError(answer.get("error") or "Paynow refused the transaction.")

    if not verify(answer):
        # Either the key is wrong or the response was tampered with in
        # transit. Both mean the browser URL cannot be trusted, so the member
        # is not sent to it.
        raise PaynowError("Paynow's reply did not verify. Check PAYNOW_INTEGRATION_KEY.")

    browser_url = answer.get("browserurl")
    poll_url = answer.get("pollurl")
    if not browser_url:
        raise PaynowError("Paynow accepted the transaction but returned no payment link.")

    return browser_url, poll_url, answer


def poll(poll_url):
    """
    Asks Paynow what became of a transaction.

    The half of the design that does not depend on a callback arriving. A
    member who paid and closed the browser is settled by this, on the next
    page load or the next cron run.
    """
    answer = parse(_get(poll_url))
    if not verify(answer):
        raise PaynowError("Paynow's status reply did not verify.")
    return answer


def outcome(status):
    """`paid`, `failed`, `refunded` or `pending` for a Paynow status word."""
    value = (status or "").strip().lower()
    if value in PAID:
        return "paid"
    if value in REFUNDED:
        return "refunded"
    if value in FAILED:
        return "failed"
    if value in PENDING:
        return "pending"

    # An unknown status is deliberately treated as pending rather than failed.
    # Paynow adding a state should leave a payment waiting for the next poll,
    # not cancel a member's place at a convention.
    logger.warning("Unrecognised Paynow status %r — treating as pending", status)
    return "pending"


# ------------------------------------------------------------------- http --


def _post(url, fields):
    return _request(url, data=urlencode(fields).encode("utf-8"))


def _get(url):
    return _request(url)


def _request(url, data=None):
    """
    One HTTP call, using the standard library.

    `requests` would read better, but it is one more package to install on a
    host where that is awkward, for two calls that urllib makes fine.
    """
    import urllib.error
    import urllib.request

    request = urllib.request.Request(
        url,
        data=data,
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "User-Agent": "aogzim-ultra-reg/1.0",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as error:
        raise PaynowError(f"Paynow answered {error.code}.") from error
    except OSError as error:
        # A timeout or a DNS failure. Said plainly, because on shared hosting
        # an outbound block is a real and unobvious cause.
        raise PaynowError(f"Could not reach Paynow: {error}") from error
