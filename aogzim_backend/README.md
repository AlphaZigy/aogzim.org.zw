# aogzim.org.zw backend

Django API behind the aogzim.org.zw website. It serves three things the static
site could not do on its own:

| Area          | What it holds                                                       |
| ------------- | ------------------------------------------------------------------- |
| **Hymnal**    | Tester sign-ups for the Play Store closed test, and hymn corrections |
| **Events**    | Events, self-registration, and status lookup by phone                |
| **Admin**     | Where all of it is reviewed, exported and managed                    |

The React site lives in `../aogzim.co.zw` and calls this at `/api`.

## The hymnal app stays offline

**The hymns app never talks to this server.** It ships its hymns inside the app
bundle and works with no network at all — that does not change.

The `Hymn` and `Verse` tables here are a **read-only mirror**, and they exist for
one reason: so the *website* can show people the hymns they want to correct.
The flow is deliberately manual at the point where it matters:

```
  someone spots an error on the website
        │
        ▼  submits a corrected verse
  Correction (pending)  ──►  you review the before/after in the admin
        │                          │
        │                          ▼  Approve
        │                    python manage.py export_corrections
        │                          │
        │                          ▼  paste into the hymns app
        │              content/source/HymnsData.ts
        │                          │
        │                          ▼  npm run content:build   (refuses bad input)
        │                    assets/content/hymnal.db
        │                          │
        ▼                          ▼  python manage.py import_hymns
  mark the correction "applied"    mirror refreshed
```

Nothing edits `HymnsData.ts` automatically. It is hand-written TypeScript with
superscript verse markers and tabs used as layout; a script rewriting it would
eventually mangle a hymn in a way the build could not catch.

## Setup

```bash
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt      # Linux/macOS: .venv/bin/pip
cp .env.example .env
python -c "from django.core.management.utils import get_random_secret_key as k; print(k())"
#   ^ put that in SECRET_KEY

.venv/Scripts/python manage.py migrate
.venv/Scripts/python manage.py import_hymns
.venv/Scripts/python manage.py createsuperuser
.venv/Scripts/python manage.py runserver
```

Then in `../aogzim.co.zw`, `npm run dev`. Vite proxies `/api` to
`http://127.0.0.1:8000`, so the website calls the same relative path in
development as in production and needs no CORS setup.

## Commands

| Command                                    | What it does                                                 |
| ------------------------------------------ | ------------------------------------------------------------ |
| `manage.py import_hymns [--dry-run]`        | Mirrors the app's built `hymnal.db`. Safe to re-run; reports adds/changes/removals. |
| `manage.py export_corrections [--out FILE]` | Prints approved corrections as text to paste into `HymnsData.ts`. |
| `manage.py test`                            | The full suite.                                              |
| `manage.py mailtest you@example.com`        | Sends one real message and reports what the mail server did. |
| `manage.py whatsapptest +263771234567`      | Sends one WhatsApp message and follows it to its final status. |
| `manage.py whatsapp_templates`              | Shows the content templates on the account, with their text. |

If the admin says an invitation was sent and it never arrives, run `mailtest`
first — it prints the settings actually in effect, which is usually enough on
its own. The commonest cause is `EMAIL_ENABLED` still being off, or `.env`
having been edited without restarting the app, so the old settings are still
loaded.

`import_hymns` finds the database via `HYMNAL_DB_PATH` (default
`../aog_hymns/assets/content/hymnal.db`). Run it after every
`npm run content:build`.

## Admin

- **Hymnal → Tester signups** — select the testers, then:
  - *Send testing invitation* emails each of them the personalised HTML
    invitation with the Play link, marks them **invited** and stamps
    `invited_at`. It skips anyone already invited and anyone without a Google
    account, and says which and why rather than quietly doing less than asked.
    A send that fails is reported and **not** recorded as invited.
  - *Resend testing invitation* is the deliberate way to send a second time.
  - *Preview the invitation* renders the message for the first selected tester,
    personalisation and all, without sending anything.
  - *Export selected as Play Console tester list* produces the plain address
    file Play wants, leaving out anything that is not a Google account (Play
    accepts those and then silently never delivers).

  The invitation is a real two-part message — HTML plus a plain-text
  alternative — sent over one SMTP connection with replies directed to
  `REPLY_TO_EMAIL`. **It only leaves the server when `EMAIL_ENABLED=True`**;
  with email off the messages go to the log and the admin says so, so a run
  that delivered nothing cannot be mistaken for one that worked.

  Adding people to Play is still a separate step: this email tells them how to
  join, but their address must also be in the Play Console tester list.

- **Messaging → Inbound messages** — WhatsApp replies, newest first, matched to
  the tester who sent them where the number is known. Tick *handled* once
  someone has dealt with one.

## WhatsApp invitations

Since email lands in spam until the domain's authentication is in place, the
same invitation can go out over WhatsApp. Three actions on the tester list send
by email, by WhatsApp, or both; *Preview* shows both messages without sending
either. The two channels are tracked separately (`invited_at` and
`whatsapp_invited_at`), because "we emailed them" and "we messaged them" are
different facts.

Configure `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN` and `TWILIO_WHATSAPP_FROM`.
With them empty the actions report that it is not configured and change nothing.

### The 24-hour rule

**This is the thing that will look like a bug and is not.** WhatsApp does not
let a business message whoever it likes. A freeform message is only delivered
within 24 hours of the recipient messaging *you*; outside that window nothing
but a template approved by Meta arrives, and Twilio returns **error 63016**.

So there are two ways to run this:

- **Sandbox, for testing.** The tester sends the sandbox join code to the
  sandbox number first. That opens the window and the invitation goes through.
- **Production.** Get a WhatsApp sender and a content template approved, then
  set `TWILIO_CONTENT_SID`. The template is used in place of the message text,
  with `{{1}}` filled with the tester's first name and `{{2}}` with the Play
  link.

  A **Card** or **Call-to-action** template puts the link in a tappable button
  instead of the body. The Play URL never changes, so it is static in the
  button and only the name needs to be a variable — set
  `TWILIO_CONTENT_VARIABLES={"1": "name"}` for those. A plain **Text**
  template needs the link in the body, so it keeps the default
  `{"1": "name", "2": "play_url"}`.

  Sending a variable the template does not have is Twilio error 63015, which
  is why the mapping is configuration rather than fixed.

  Button labels are capped at **20 characters** by WhatsApp.

  **Not the `customer_care_*` templates.** Twilio creates three samples on
  every account. They are approved, so they send — carrying Twilio's own
  customer-service wording rather than yours, and the recipient has no way to
  tell it was a mistake. To see what any template actually says:

  ```bash
  python manage.py whatsapp_templates
  ```

The admin explains 63016 in plain words rather than showing the bare code.

### Replies

Twilio POSTs to `/whatsapp/inbound/`, which records the message and answers
with TwiML — currently *"Thank you for your message. God bless you."* in
`messaging/views.py`.

Set that URL as the webhook on your WhatsApp sender in the Twilio console, and
put the same URL in `TWILIO_WEBHOOK_URL`: behind Passenger the URL Django
reconstructs can differ from the one Twilio signed, which makes a valid
signature look invalid. Every call is checked against that signature, because
the endpoint is public and unauthenticated.

Replies are stored rather than only answered — a reply is the one moment a
tester tells you something unprompted, and an auto-reply alone would swallow
it.

### Why "sent" is not "arrived"

`messages.create` returns the instant Twilio accepts a message, with status
`queued`. Delivery is decided afterwards, and that is where a send that looked
fine actually fails — the number is not on WhatsApp, the 24-hour window is
shut, the template was not approved.

So the admin says **queued**, and the outcome is recorded separately:

- Set `TWILIO_STATUS_CALLBACK_URL` to `https://api.aogzim.org.zw/whatsapp/status/`.
  Twilio then reports each message's fate, and **Messaging → Outbound
  messages** shows it — failures in red with the error code.
- Without that URL set, nothing ever contradicts "queued".

To chase a specific message:

```bash
python manage.py whatsapptest +263771234567   # send one and follow it to the end
python manage.py whatsapptest --recent        # the last 20, with error codes explained
```

It prints the settings in effect, sends, then polls Twilio until the status is
final, and translates the error code into what to do about it.
- **Hymnal → Corrections** — each one shows the current wording and the proposed
  wording side by side, changed lines marked. *Approve* / *Reject*, then
  *Mark as applied* once the hymn has been rebuilt.
- **Hymnal → Hymns** — read-only. Editing here would be overwritten by the next
  import and would never reach the app.
- **Events → Events** — create an event, set `status` to *Open*, and tick only
  the questions that event needs. Drafts are invisible to the website.
- **Events → Registrations** — filter by event, region or status; *Export
  selected as CSV* for the registration desk.

## API

| Method | Path                             | Purpose                          |
| ------ | -------------------------------- | -------------------------------- |
| POST   | `/api/hymnal/testers/`           | Tester sign-up                   |
| GET    | `/api/hymnal/hymns/`             | Hymn index (`?collection=`)      |
| GET    | `/api/hymnal/hymns/<coll>/<no>/` | One hymn with its verses         |
| POST   | `/api/hymnal/corrections/`       | One proposed verse correction    |
| GET    | `/api/events/`                   | Events the public may see        |
| GET    | `/api/events/<slug>/`            | Event detail and its form fields |
| POST   | `/api/events/<slug>/register/`   | Self-registration                |
| POST   | `/api/events/status/`            | Look up a registration by phone  |

Every write endpoint is unauthenticated, so each carries a honeypot field, an
IP rate limit (`submit`: 20/hour, `lookup`: 60/hour) and records the caller's
IP and user agent for after-the-fact triage.

Phone numbers are normalised to E.164 on the way in, so `0771234567`,
`+263 77 123 4567` and `263771234567` are one number — a duplicate registration
is caught and the status lookup finds it however it is typed.

## Deployment

The API runs on its own subdomain, **api.aogzim.org.zw**, on cPanel via
Passenger. Step-by-step instructions for that exact box are in
[DEPLOY.md](DEPLOY.md).

Two settings carry the whole difference between here and there:

| | local | api.aogzim.org.zw |
| --- | --- | --- |
| `URL_PREFIX` | `api/` — matches the path the Vite dev server proxies | empty — the app is the whole subdomain |
| `CORS_ALLOWED_ORIGINS` | the Vite dev server | `https://www.aogzim.org.zw` |

So the endpoints are `http://localhost:8000/api/hymnal/hymns/` in development
and `https://api.aogzim.org.zw/hymnal/hymns/` in production, and the website
reaches both through `VITE_API_URL`.

CORS is required in production and not merely nice to have: the site and the
API are different origins, so an unlisted website origin means the browser
blocks every call.

## Email

Off until `EMAIL_ENABLED=True`; everything works without it and messages are
printed to the log instead — the admin says so plainly, so a run that delivered
nothing cannot be mistaken for one that worked.

cPanel mail on this account is **SSL on port 465**, not STARTTLS:

```ini
EMAIL_HOST=mail.aogzim.org.zw
EMAIL_PORT=465
EMAIL_USE_SSL=True
EMAIL_USE_TLS=False
EMAIL_HOST_USER=support@aogzim.org.zw   # the full address is the username
```

Django refuses to start with both SSL and TLS on, so SSL wins when it is asked
for rather than letting that become a crash on boot.

### One mailbox per kind of message

A single sending address means a tester replying "how do I install this?" lands
in the same inbox as a contact-form notice. Each purpose is addressed
separately, and each falls back to `DEFAULT_FROM_EMAIL` when unset:

| Purpose | Setting | Suggested |
| --- | --- | --- |
| Tester invitations | `INVITATION_FROM_EMAIL` / `INVITATION_REPLY_TO` | `support@` — testers reply asking for help installing |
| Staff notifications | `NOTIFY_FROM_EMAIL` | `info@` — general enquiries |
| Sign-in / account | `SECURITY_FROM_EMAIL` | `support@` |
| Everything else | `DEFAULT_FROM_EMAIL` | `info@` |

`SECURITY_FROM_EMAIL` is wired but unused: **there is no two-factor
authentication in this project**. The entry exists so that adding sign-in
messages later is a line of configuration rather than a code change. Adding
`developer@` for a fourth purpose is one entry in `EMAIL_SENDERS`.

One mailbox authenticates the SMTP connection; the From address is set per
message. Most cPanel hosts let an authenticated account send as any address on
the same domain — if yours refuses, make `EMAIL_HOST_USER` match the address
invitations go out as.
