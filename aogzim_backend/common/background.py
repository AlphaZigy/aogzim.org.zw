"""
Work that happens after the response has gone out.

There is no Celery here, and on the shared cPanel host there is nowhere to run
a worker even if there were. What there is: a handful of jobs — sending an
invitation, mostly — that must not be on the critical path of a form
submission. Handing an SMTP server and then Twilio a request while somebody
waits on a spinner turns a form that should take 200ms into one that takes
four seconds, and every failure becomes a 500 on a signup that actually worked.

So: a daemon thread, started once the transaction has committed.

Two things this deliberately is not.

**It is not a queue.** Nothing is persisted and nothing is retried. If the
worker process is recycled mid-send, the job is gone. That is acceptable only
because every caller records what it did on the row itself, and there is a
management command that sweeps up whatever was missed — `send_pending_invitations`.
The thread is the fast path; the sweep is the guarantee.

**It is not a way to do heavy work.** A thread here still belongs to the web
process and still holds a database connection while it runs. This is for one
or two network calls, not for generating a report.
"""

import logging
import threading

from django.conf import settings
from django.db import close_old_connections, transaction

logger = logging.getLogger(__name__)


def _run(work, name):
    try:
        work()
    except Exception:  # noqa: BLE001 - a background job must never take the process with it
        logger.exception("Background job %s failed", name or work)
    finally:
        # This thread opened its own connection. Left behind, they accumulate
        # until the database refuses new ones — which on a shared host is a
        # limit measured in tens, not thousands.
        close_old_connections()


def defer(work, *, name=""):
    """
    Run `work()` after the current transaction commits, off the request thread.

    Runs inline instead when `BACKGROUND_TASKS_INLINE` is set, which is what
    the test suite does: a test that has to sleep and hope is a test that fails
    on a slow machine and passes on a fast one.

    `transaction.on_commit` rather than starting the thread immediately —
    otherwise the thread can read the database before the row it was told
    about exists, and the bug only appears under load.
    """
    if getattr(settings, "BACKGROUND_TASKS_INLINE", False):
        transaction.on_commit(lambda: _run(work, name))
        return

    def start():
        thread = threading.Thread(target=_run, args=(work, name), daemon=True)
        thread.name = f"background:{name}" if name else "background"
        thread.start()

    transaction.on_commit(start)
