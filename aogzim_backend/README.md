# aogzim.org.zw backend

Django API behind the aogzim.org.zw website. It serves three things the static
site could not do on its own:

| Area         | What it holds                                                        |
| ------------ | -------------------------------------------------------------------- |
| **Hymnal**   | Tester sign-ups for the Play Store closed test, and hymn corrections  |
| **Events**   | Mashava Ultra-REG: events, registrations, payments, roles and 2FA     |
| **Admin**    | Where all of it is reviewed, exported and managed                     |

Two front ends call it:

| | Lives in | Talks to |
| --- | --- | --- |
| The church website | `../aogzim.co.zw` | `/api` |
| Mashava Ultra-REG, the organiser portal | `../mashava-reg` | `/api` |

### The apps, and why there are several

The event registration module follows the specification's own grouping of
tables (section 12.2), so each app is one of its groups:

| App | Holds |
| --- | --- |
| `accounts` | users, roles, permissions, sign-in challenges, access tokens |
| `org` | regions and assemblies — the lists every report groups by |
| `events` | events, categories, pricing periods, prices, form fields, staff assignments |
| `registrations` | contacts, attendees, registrations and their field answers |
| `payments` | payments, the line items linking them to registrations, gateway messages |
| `audit` | who did what, when |
| `hymnal`, `messaging`, `common` | the earlier hymnal work, WhatsApp, and shared helpers |

The dependency runs one way: `events` knows about `accounts`, never the
reverse.

### The distinction the whole thing turns on

A phone number does **not** identify an attendee. A parent registering three
children is one contact, three attendees, three registrations and one payment.
An earlier version of the `events` app made `(event, phone)` unique and could
not represent that; it was replaced rather than extended.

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
| `manage.py seed_rbac [--prune] [--grant-superusers]` | Writes the permission catalogue and the five standard roles. Idempotent; re-run after any deploy that adds a permission. |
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
| POST   | `/api/auth/login/`               | Step one: email and password     |
| POST   | `/api/auth/resend-code/`         | A fresh 2FA code                 |
| POST   | `/api/auth/verify-2fa/`          | Step two: the emailed code       |
| GET    | `/api/auth/me/`                  | The signed-in user and their permissions |
| POST   | `/api/auth/logout/`              | Revokes the token used           |
| POST   | `/api/auth/logout-everywhere/`   | Revokes every token for the user |
| GET    | `/api/events/public/`            | Active events, unauthenticated   |
| GET    | `/api/events/public/<slug>/`     | One event, its categories and today's prices |
| GET/POST | `/api/events/`                 | The organiser's events / create one |
| GET/PATCH/DELETE | `/api/events/<id>/`    | Detail, edit, delete             |
| POST   | `/api/events/<id>/state/`        | Active and registration-open switches |
| GET/POST | `/api/events/<id>/categories/` | Categories                      |
| GET/POST | `/api/events/<id>/pricing/`    | Pricing periods                  |
| GET/PUT | `/api/events/<id>/prices/`      | The whole price grid, in one request |
| GET/POST | `/api/events/<id>/fields/`     | The registration form's questions |
| GET    | `/api/events/<id>/permissions/`  | What this user may do on this event |
| GET    | `/api/events/<id>/audit/`        | The last hundred changes         |
| POST   | `/api/events/public/<slug>/register/` | Member self-registration    |
| POST   | `/api/registrations/status/`     | Public lookup by phone           |
| GET/POST | `/api/events/<id>/registrations/` | The organiser's list / register at a desk |
| POST   | `/api/registrations/<ref>/cancel/` | Cancel one                     |
| GET    | `/api/org/regions/`              | Regions with their assemblies    |
| POST   | `/api/payments/initiate/`        | Start an online payment          |
| POST   | `/api/payments/status/`          | Check one — polls the gateway    |
| POST   | `/api/payments/webhook/paynow/`  | Paynow's verified callback       |
| GET/POST | `/api/events/<id>/payments/`   | The organiser's list / record cash |
| POST   | `/api/payments/<ref>/refresh/`   | Ask the gateway again            |
| POST   | `/api/payments/<ref>/refund/`    | Record a reversal                |
| GET    | `/api/events/<id>/statistics/`   | Everything the dashboard draws   |
| GET/POST/DELETE | `/api/events/<id>/organisers/` | Who staffs this event     |
| GET/POST | `/api/auth/people/`            | Organiser accounts / create one   |
| PATCH  | `/api/auth/people/<id>/`         | Edit somebody                    |
| POST   | `/api/auth/people/<id>/access/`  | Disable or re-enable an account  |
| PUT    | `/api/auth/people/<id>/roles/`   | Set the roles somebody holds     |
| GET    | `/api/auth/roles/`               | The roles, and the permission catalogue |

The public endpoints are separated by a `public/` prefix rather than by
serializer alone, so a route added to the organiser side later cannot become
world-readable by accident. They carry a deliberately narrow serializer:
capacity, internal contacts and pricing history are absent by construction.

The price grid is read and written whole. Saving cell by cell would leave an
event half-priced whenever a connection drops at a venue, and a half-priced
event silently refuses registrations for the categories that did not save.

The public hymnal write endpoints are unauthenticated, so each carries a
honeypot field, an IP rate limit (`submit`: 20/hour, `lookup`: 60/hour) and
records the caller's IP and user agent for after-the-fact triage. Sign-in has
its own limit (`auth`: 12/hour) which, with the five-attempt cap on each
challenge, is what keeps a six-digit code out of reach of guessing.

### Registering

One request carries one contact and any number of attendees, because that is
the shape section 4.2 describes: a parent registering three children is one
contact, three attendees, three registrations and one payment. It is written in
a single transaction — two children registered and the third lost to a dropped
connection is worse than an error, since nobody can tell which happened.

`registrations/services.py` is the only place a registration is created, and
both doors go through it: the public form and an organiser at a desk. They
differ in who is recorded as the source and whether the registration window may
be overridden, not in what a registration is.

Three refusals are worth knowing, all 409 with a `code`:

| `code` | Meaning |
| --- | --- |
| `duplicate` | Someone with this name and number is already registered. A **warning** (section 8.4) — the same payload with `acknowledge_duplicates` goes through. |
| `capacity` | Fewer places left than attendees submitted. Checked before anything is written, and against the number actually being registered. |
| `closed` | Registration is closed, or outside the window. |
| `no_price` | A paid event with no price for that category today. It stops rather than charging nothing. |

The administrator-defined questions are validated in `registrations/fields.py`
against the event's own configuration — there is no serializer that could be
written in advance for a field invented last week.

### Payments

Paynow — EcoCash, OneMoney, ZIPIT and cards. Spoken directly in
`payments/paynow.py` rather than through an SDK: it is three form posts and a
hash, and every byte on the wire is visible in one file.

**The hash is the protocol.** Every message in both directions carries one: the
concatenation of every other value, in order, plus the integration key,
SHA-512, upper case. A callback whose hash does not verify is stored and
ignored, never acted on.

**Idempotency is a database constraint, not a check.** The key is the gateway's
reference *and the status* — Paynow reports a transaction as Created, then
Sent, then Paid, and keying on the reference alone would make the Paid that
matters look like a duplicate of the Created that preceded it. Two callbacks
arriving at once would both pass a "have we seen this?" query; only the unique
index stops the second.

**Nothing takes "paid" from a browser.** A payment settles from a verified
callback, from a server-side poll, or from an organiser recording cash under
their own name — and that organiser is in the audit log.

Section 9.5's five situations each have a test in `payments/test_api.py`: the
browser closes after paying, the callback arrives twice, it arrives late, it
arrives out of order, the payment is reversed.

**What the tests cannot prove** is that Paynow accepts what we send. Run
`python manage.py paynowtest` on the server, then
`paynowtest --initiate 1.00` and pay the link. Until that has settled, treat
the integration as unproven.

### Administration, and the Django admin

The Django admin is still there, and it is still the way back in when the role
configuration itself is broken. But it is no longer where the work happens:
creating events, categories, pricing, questions, organisers and accounts all
live in the portal, behind the permission catalogue.

That matters because the alternative was giving a church administrator a
superuser account so they could add an organiser — which is one mis-click from
deleting a table, and gives them every permission in the system to do one job.

Two rules in `accounts/admin_api.py` are worth knowing:

* **Nobody changes their own roles.** The endpoint refuses it outright, so no
  account can quietly widen its own access.
* **Only a superuser grants a role covering every event.** That is the role
  that skips per-event assignment entirely.

### Reports, and the finance gate

`GET /events/<id>/statistics/` returns everything the dashboard draws — counts,
trend, regional breakdown, logistics from the custom-field answers — in one
request. The financial block is **absent** from the response for a caller
without `reports.financial`, not zeroed and not merely hidden by React.
Section 16.1 asks what happens when an organiser may register but not see
finances; `events/test_statistics.py` answers it.

### Sign-in, and who may do what

Organisers sign in in two steps: email and password, then a six-digit code
emailed to the same address. Success issues a bearer token that expires in
twelve hours and can be revoked.

Authorisation is `Role Permission AND Event Assignment`. A Registration
Officer assigned to NYC 2026 does not see National Assembly 2026; a role
marked *covers every event* skips the assignment check. It is evaluated in
`accounts/access.py` and enforced by the DRF permission classes in
`accounts/api.py`, which refuse any view that forgets to declare what it
needs. The permission list the portal receives is for deciding what to
render — the server re-checks every request.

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
| `URL_PREFIX` | `api/` — matches the path the Vite dev servers proxy | empty — the app is the whole subdomain |
| `CORS_ALLOWED_ORIGINS` | the two Vite dev servers | the website and `https://events.aogzim.org.zw` |
| `DATABASE_URL` | unset — SQLite beside the project | unset — SQLite too, while the registration module is being built. MySQL is one line away when the volumes justify it. |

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
