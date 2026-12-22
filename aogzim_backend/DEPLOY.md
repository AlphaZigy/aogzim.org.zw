# Deploying to cPanel — api.aogzim.org.zw

Written for the app you created:

| | |
| --- | --- |
| Application root | `/home/aogzimorg/api` |
| Virtualenv | `/home/aogzimorg/virtualenv/api/3.12` |
| Python | 3.12 |
| Domain | `api.aogzim.org.zw` |

The API is on its own subdomain, so it is the **whole host** — endpoints are
`https://api.aogzim.org.zw/hymnal/…`, not `/api/hymnal/…`. That is what
`URL_PREFIX=` (empty) in the production `.env` sets.

Two things go online, and only two:

| From this repo | To | What it is |
| --- | --- | --- |
| `aogzim_backend/` | `api.aogzim.org.zw` → `/home/aogzimorg/api` | The Django API (Python app) |
| `mashava-reg/dist/` (after a build) | `events.aogzim.org.zw` → `/home/aogzimorg/events` | The events portal (static files) |

The church website (`aogzim.co.zw/`) and the hymns app (`aog_hymns/`) are
deployed separately and are not covered here, apart from section 4 and 6.

---

## Every later update — the short version

Most deploys are this, and nothing more. The long sections below are for a
first install or for when something goes wrong.

1. **Back up the database first**, on the server:

   ```bash
   sqlite3 /home/aogzimorg/api/db.sqlite3 ".backup /home/aogzimorg/backups/api-before-$(date +%F).sqlite3"
   ```

2. **Upload the API code** — the folders and files listed in section 1,
   overwriting what is there. Never the things on the "do not upload" list.

3. **On the server:**

   ```bash
   source /home/aogzimorg/virtualenv/api/3.12/bin/activate
   cd /home/aogzimorg/api
   pip install -r requirements.txt
   python manage.py migrate
   python manage.py collectstatic --noinput
   python manage.py seed_rbac
   python manage.py check --deploy
   mkdir -p tmp && touch tmp/restart.txt
   ```

   `seed_rbac` is not optional: a release that adds or changes a permission or
   a role does nothing for anyone until it has run. It is safe to run every
   time. When a release retires a role, it moves the people holding it to the
   replacement and prints their names — read that output.

4. **Build and upload the portal** — section 6b: `npm run build` in
   `mashava-reg/`, then the contents of `dist/` to `/home/aogzimorg/events`,
   replacing the old files. Keep the `.htaccess` that is already there.

5. **Check** — section 7, then sign in to the portal and open one event. After
   a release that touches money, also download the treasurer's report for one
   event and open it (section 6d).

If a new setting appears in `.env.production.example`, copy it into the
server's `.env` before step 3. Settings left out fall back to their defaults.

---

## 1. Replace the starter project

`django-admin startproject config .` created its own `config/` and `manage.py`.
Those are placeholders — **this project's files replace them**. Upload these
from `aogzim_backend/` to `/home/aogzimorg/api`, overwriting what is there:

```
accounts/   audit/      checkin/    common/     config/
events/     finance/    hymnal/     logistics/  messaging/
org/        payments/   programme/  registrations/
templates/

manage.py   passenger_wsgi.py   requirements.txt   .env.production.example
```

Every folder is a Django app the settings load, or (`templates/`) the system
console's own pages; leave one out and the server will not start or the
console's Health and Logs pages will fail. When a release adds a folder, it is
added to this list.

Do **not** upload:

| Leave behind | Why |
| --- | --- |
| `.env` | The server has its own, with the live passwords. Yours would replace them. |
| `db.sqlite3` | Your local test database. Uploading it **overwrites the live data**. |
| `.venv/`, `.venv-dj6/` | Windows virtualenvs; the server has its own at `~/virtualenv/api/3.12`. |
| `media/` | Local test uploads. The live one holds real event banners. |
| `staticfiles/` | Rebuilt on the server by `collectstatic`. |
| `logs/`, `__pycache__/`, `tmp/` | Local by-products. |
| `*.zip` | Old local archives, not part of the app. |

The `.gitignore` already keeps all of these out of the repository.

## 2. Install

```bash
source /home/aogzimorg/virtualenv/api/3.12/bin/activate
cd /home/aogzimorg/api
pip install -r requirements.txt
```

This pins Django 6.1 — the version you already installed. The whole test suite
passes on it.

## 3. Configure

```bash
cp .env.production.example .env
python -c "import secrets; print('SECRET_KEY=' + secrets.token_urlsafe(64))" >> .env
nano .env          # delete the empty SECRET_KEY= line the template left, check the rest
```

That appends a fresh key straight to `.env`, so there is no copy-paste step to
get wrong. `token_urlsafe` is used rather than Django's `get_random_secret_key`
for one practical reason: Django's alphabet includes `$`, and django-environ
reads a value starting with `$` as a reference to another variable — about one
key in fifty fails to load. This one is letters, digits, `-` and `_` only, at
516 bits, which nothing in a shell, an editor or an `.env` parser treats as
special.

The three that matter:

```ini
ALLOWED_HOSTS=api.aogzim.org.zw
URL_PREFIX=                                  # empty: the app is the whole subdomain
CORS_ALLOWED_ORIGINS=https://www.aogzim.org.zw,https://aogzim.org.zw,https://events.aogzim.org.zw
```

`CORS_ALLOWED_ORIGINS` is not optional now. The website, the registration
portal and the API are on three different hosts, so every call from a browser
is cross-origin; if an address is missing here the browser blocks the lot and
the pages just show "we could not reach the server".

`.env` sits in `/home/aogzimorg/api`, which is outside `public_html` — nothing
there is reachable over the web.

### The database — SQLite, for now

`DATABASE_URL` stays unset, so the data lives in `db.sqlite3` beside the
project. That is what the site already runs on, and it stays that way while the
event registration module is still being built and iterated on.

MySQL is what the specification asks for and where this ends up. The code is
ready for it: PyMySQL is installed, and `config/settings.py` applies utf8mb4
and strict mode the moment a `mysql://` URL appears in `.env`. The right time
to switch is when registration goes live and the volumes are real.

### Once only: moving off the old hymns-only database

**Skip this section if the events portal is already running on the server.**
It applies only to the first deploy onto the database the site had before the
registration module — the one holding only hymn corrections, tester sign-ups
and WhatsApp records. To tell which you have:

```bash
python manage.py showmigrations accounts | head -3
```

If that lists migrations with `[X]`, the new schema is already there: skip to
section 5 and use plain `migrate`. If it errors with `no such table`, or the
`accounts` app has no migrations applied, follow this section.

That release changed the user model — sign-in is by email, and there is no
username field any more — and replaced the `events` tables outright. Neither
change can be applied on top of the old `db.sqlite3`: `migrate` will
either refuse, or appear to succeed while the old tables are still underneath.

So the live data is **carried across** instead. Nothing is lost — every tester
sign-up, hymn correction and WhatsApp record comes with it.

**On the server, before uploading anything:**

```bash
cd /home/aogzimorg/api
source /home/aogzimorg/virtualenv/api/3.12/bin/activate

cp db.sqlite3 db.sqlite3.before-reg-module
python manage.py dumpdata hymnal messaging --indent 2 --natural-foreign > carry-over.json
```

Keep both. `db.sqlite3.before-reg-module` is the way back if anything goes
wrong; `carry-over.json` is what goes into the new database.

**Then upload the code and run:**

```bash
mv db.sqlite3 db.sqlite3.old                  # moved aside, not deleted
python manage.py migrate                      # builds the new schema
python manage.py loaddata carry-over.json     # the tester and hymn data back
python manage.py seed_rbac --grant-superusers
python manage.py createsuperuser              # asks for an email now
python manage.py import_hymns
```

Only `hymnal` and `messaging` are carried. `auth`, `admin` and `sessions` are
deliberately left behind — the old accounts are keyed on a username field that
no longer exists, so they are recreated by `createsuperuser`, and a session
table is not worth keeping.

Confirm the carry-over landed before deleting anything:

```bash
python manage.py shell -c "from hymnal.models import TesterSignup, Correction; print(TesterSignup.objects.count(), Correction.objects.count())"
```

If those match what the site had, `db.sqlite3.old` can go.

## 4. The hymnal database

`import_hymns` needs the file the hymns app builds. On your machine:

```bash
cd aog_hymns && npm run content:build
```

then upload `assets/content/hymnal.db` to `/home/aogzimorg/api/content/hymnal.db`
(matching `HYMNAL_DB_PATH` in `.env`).

Re-upload and re-run `import_hymns` after every hymn correction you apply.

## 5. Migrate and start

Already done if you followed the carry-over above. On a fresh box:

```bash
python manage.py migrate
python manage.py collectstatic --noinput      # the admin's own CSS
python manage.py import_hymns                 # expect 170 songs, 786 verses
python manage.py seed_rbac --grant-superusers # the permissions and the standard roles
python manage.py createsuperuser              # asks for an email, not a username
```

`seed_rbac` writes the permission catalogue and the standard roles — three
tiers, and two duties with rights of their own:

| Role | Where | Who |
| --- | --- | --- |
| System Administrator | everything | The developer. Only a superuser grants it. |
| Events Team | every event | Run the events; appoint everyone below, each other and treasurers included. |
| Overall Treasurer | every event | Verifies money, approves and pays spending. |
| Organiser — own region | one event | Their region's people: register, correct, take cash, download lists, scan. |
| Organiser — whole event | one event | The same, for every region. |
| Event Treasurer | one event | The treasurer's rights on that event only. |
| Gate helper | one event | Ushers: scan people in, nothing else. |

Secretary, logistics and programme are duties events team members take on, not
separate access. The first release's Event Coordinator is now "Organiser —
whole event"; its Logistics, Secretary / Programme, Registration Desk and Viewer
roles are retired, and their holders are moved to "Organiser — whole event"
the first time `seed_rbac` runs.

It is idempotent, and it has to be re-run after any deploy that adds a
permission or a role — without it, a role silently holds one capability fewer
than it should. It never takes a role away from a person. The standard roles
have their permissions **reset** to the catalogue on every run, so a change
made to one in the admin does not survive the next deploy — to adjust a role,
copy it under a new name; roles created that way are left alone.

Run `createsuperuser` **after** `seed_rbac` if you can, or re-run
`seed_rbac --grant-superusers` afterwards: the portal refuses a sign-in from an
account with no role, on the grounds that signing someone in to a set of empty
screens reads as a broken system rather than a missing role.

Then set the cPanel Python App's **Application startup file** to
`passenger_wsgi.py` and **Application Entry point** to `application`, and hit
Restart. After any later code change:

```bash
mkdir -p tmp && touch tmp/restart.txt
```

## 6. Point the website at it

In `aogzim.co.zw/.env.production`:

```ini
VITE_API_URL=https://api.aogzim.org.zw
```

Then `npm run build` and upload `dist/` to the main domain's `public_html`.
The value is baked in at build time, so the site must be rebuilt if it changes.

## 6b. The registration portal — events.aogzim.org.zw

Mashava Ultra-REG is a separate application with its own dark design system,
so it gets its own subdomain rather than living inside the church site.

1. **cPanel → Domains → Create A New Domain**: `events.aogzim.org.zw`, with a
   document root of `/home/aogzimorg/events`. It is static files only — no
   Python app, because it talks to the API on `api.aogzim.org.zw`.
2. Build it locally and upload:

```bash
cd mashava-reg
npm install
npm run build          # VITE_API_URL comes from .env.production
```

Upload the contents of `dist/` — **including `img/logo.png` and the icons**,
which the brand lockup and the installed app icon both need — to
`/home/aogzimorg/events`, and put an
`.htaccess` beside them so a refresh on `/events/nyc-2026` does not 404:

```apache
<IfModule mod_rewrite.c>
  RewriteEngine On
  RewriteBase /
  RewriteRule ^index\.html$ - [L]
  RewriteCond %{REQUEST_FILENAME} !-f
  RewriteCond %{REQUEST_FILENAME} !-d
  RewriteRule . /index.html [L]
</IfModule>
```

3. Turn on AutoSSL for the new subdomain, and confirm
   `https://events.aogzim.org.zw` is in `CORS_ALLOWED_ORIGINS` in the API's
   `.env`. Without it, sign-in fails with a message about not reaching the
   server and nothing in the API log — the browser blocks the request before
   it is ever sent.

## 6c. The system console and the audit seal

`https://api.aogzim.org.zw/admin/` is the system console, for the developer
only: only a superuser can sign in, staff status alone opens nothing.
`https://events.aogzim.org.zw/admin` redirects there. Its index links two pages
of its own, **Health** (database, migrations, the audit chain, the daily seal,
email, disk space, recent errors) and **Logs**.

Everything added, changed or deleted in the console asks for a reason and is
written to the audit log with the old and new values. The events team sees
those entries in the event's history in the portal.

The audit log is a chain: each entry carries a keyed hash of itself and of the
entry before, so an entry changed or deleted outside the system — in the
database, by a script — shows on the Health page. Two settings in `.env`, set
once:

```ini
# Copy the current SECRET_KEY's value here, once, and never change it again.
AUDIT_CHAIN_KEY=
# Who receives the daily seal: the treasurer and an events team member.
AUDIT_SEAL_EMAILS=treasurer@aogzim.org.zw,events@aogzim.org.zw
```

Then a daily cPanel cron job, which checks the chain and emails the seal (the
latest entry's number and hash) to those people:

```bash
cd /home/aogzimorg/api && /home/aogzimorg/virtualenv/api/3.12/bin/python manage.py audit_seal
```

The emailed seal is what proves, later, that the log was not rebuilt by
someone holding the key. To check the log, or one emailed seal:

```bash
python manage.py verify_audit
python manage.py verify_audit --seal 1234:9f2c...
```

If either ever reports a break: do not repair it. Keep the database as it is,
keep the seal emails, and tell the events team.

## 6d. Money: EcoCash, receipts and the treasurer's report

There is no payment gateway. Members pay their organiser in cash, or send
EcoCash to the church's number; organisers record both in the portal under
**Payments → Record a payment**.

- **The EcoCash number** is set by a treasurer on the Payments page — for one
  event by its treasurer, for the whole church by the overall treasurer. It is
  never edited: a new number takes over from its date, and every payment keeps
  the number it was sent to. Until a number is set, EcoCash cannot be
  captured, and members are not shown one. **Set it before registration
  opens.**
- **EcoCash** is captured with the transaction ID from the payer's message.
  One ID pays once. It counts only when a treasurer — not whoever captured it
  — finds it on the EcoCash statement and ticks it under **To check**.
  "Not on statement" sends it back with a reason.
- **Cash** confirms the member at once and gives a receipt number
  (`EVENTCODE-R0001`, counting up per event). The organiser then hands the
  cash to the treasurer, who ticks it under **To check**, so cash still held
  by an organiser is always visible.
- **Downloads** — the registrations list (spreadsheet or printable PDF), the
  payments spreadsheet, and the **treasurer's report** (PDF on the church
  letterhead, signed and filed). Each is recorded in the audit log before it
  is made and carries that entry's number in its reference; if the log cannot
  be written, the download is refused.
- **Corrections** to names and details keep the old value, who changed it,
  when and why, on the registration and in the audit log. The category and
  price cannot be "corrected".

The release that introduced this adds two Python packages (ReportLab and
openpyxl — `pip install -r requirements.txt` covers them) and a migration
that numbers every payment already paid, in the order it was paid.

## 7. Check it

```bash
curl -s -o /dev/null -w '%{http_code}\n' https://api.aogzim.org.zw/hymnal/hymns/   # 200
curl -s -o /dev/null -w '%{http_code}\n' https://api.aogzim.org.zw/admin/          # 302
python manage.py verify_audit                                                      # all entries check out
```

Then sign in to the console and open **Health**: everything should be OK
except, until they are set, the daily seal.

Then open `https://www.aogzim.org.zw/hymnal/corrections` — if the hymn list
appears, the subdomain, CORS and the build all agree. If it says it cannot
reach the server, open the browser console: a CORS message means
`CORS_ALLOWED_ORIGINS`, a 404 means `URL_PREFIX`.

---

## If something goes wrong

**Redirect loop on https.** The host is terminating TLS somewhere that does not
tell Django. Set `SECURE_SSL_REDIRECT=False` in `.env` and let Apache handle the
redirect. Do not reach for `TRUST_PROXY_SSL_HEADER` unless you know the proxy
strips client-supplied `X-Forwarded-Proto` — otherwise anyone can claim their
request was secure by adding a header.

**`ModuleNotFoundError: No module named 'django'`.** Passenger is running the
system Python instead of your virtualenv. cPanel normally points it at the right
one, but if it has not, add this to the top of `passenger_wsgi.py`, above the
imports — it re-executes under the correct interpreter:

```python
INTERP = os.path.expanduser("~/virtualenv/api/3.12/bin/python")
if sys.executable != INTERP:
    os.execl(INTERP, INTERP, *sys.argv)
```

**Still "It works!" after deploying.** The stub `passenger_wsgi.py` cPanel
generated is still in place, or the app has not been restarted.
`touch tmp/restart.txt`.

**Admin has no styling, or its CSS 404s.** `collectstatic` has not run, or was
run before a change that added a file. Re-run it and restart:

```bash
python manage.py collectstatic --noinput && touch tmp/restart.txt
```

Until it does, static URLs fall back to unhashed names — the admin renders
unstyled rather than failing. Earlier this was a 500 on *every* admin page
(`ValueError: Missing staticfiles manifest entry for 'admin/css/base.css'`),
because the manifest storage raises on a name it cannot find and the admin's
base template asks for its stylesheet before anything else renders. The JSON
API was unaffected throughout, which is the tell: templates break, endpoints do
not. See `config/storage.py`.

**500 with nothing useful.** Ask the deployment what broke, rather than
guessing from the code:

```bash
python manage.py admin_doctor     # every admin page, with tracebacks
tail -n 60 logs/django.log        # or stderr.log in the app root
```

`admin_doctor` signs in as a superuser, requests each admin page against the
real database and settings, and prints the traceback for anything that is not
200. It only issues GETs, so it is safe on the live site.

Tracebacks reach `stderr.log` and `logs/django.log` because of the `LOGGING`
block in settings. Before that existed, Django's default sent them to
`mail_admins` with no `ADMINS` configured — so a crash on the live site was
genuinely silent. Setting `DEBUG=True` to see an error is a last resort, and
never while the site is public.

**`no such table: accounts_user`, or `no such column`.** `migrate` ran against
the old `db.sqlite3`. Follow the carry-over in section 3: the old file is moved
aside and a new one built, rather than migrated in place.

**`IntegrityError` from `loaddata`.** It was run twice, or run after the site
had already taken new sign-ups into the new database. Restore
`db.sqlite3.before-reg-module`, re-dump, and start the carry-over again.

**Sign-in says the code could not be sent.** That is a 503 and it is honest:
the mail server refused. Check `SECURITY_FROM_EMAIL` and the mailbox password.
Do not work around it by turning 2FA off for everyone — turn it off for one
account (`two_factor_enabled` in the admin) while you fix the mailbox.

**Signed in, but every section is missing.** The account holds no role, or
`seed_rbac` has not been run since a permission was added. Run
`python manage.py seed_rbac` and check the user's roles in the admin. A
superuser is never locked out this way — they hold every permission whether or
not a role has been granted.

**Paynow rejects every hash.** Almost always a trailing space on
`PAYNOW_INTEGRATION_KEY`, or the numeric integration *id* pasted in where the
key belongs. `python manage.py paynowtest` checks for both.

**Payments settle late, or only when someone opens the page.** Paynow could
not reach `PAYNOW_RESULT_URL`. Payments still settle — the server polls the
gateway whenever a payment is looked at — but the member waits instead of
being told at once. Check the URL is public, HTTPS, and exactly
`https://api.aogzim.org.zw/payments/webhook/paynow/`.

## Backups

`db.sqlite3` holds every tester sign-up, hymn correction, registration and
payment. It is one file — copy it off the server on a schedule, as a cPanel
cron job:

```bash
sqlite3 /home/aogzimorg/api/db.sqlite3 ".backup /home/aogzimorg/backups/api-$(date +%F).sqlite3"
```

`.backup` rather than `cp`: a plain copy of a file being written mid-transaction
can capture a torn page, and the copy then looks fine until the day you need it.

Section 11.4 of the specification asks for more than a dump that is assumed to
work — restore one occasionally and run `python manage.py check` against it. A
backup nobody has ever restored is a hope, not a backup.

---

## Keeping mail out of spam

Delivery working and mail landing in the inbox are different problems. Once a
message is accepted by the server, where it ends up is decided almost entirely
by **whether the domain proves the mail is really from it**.

### The three DNS records, in order of impact

cPanel has a tool for this: **Email → Email Deliverability**. It checks
`aogzim.org.zw`, shows which records are missing, and offers to install them.
Start there — it does the work and tells you the exact values.

| Record | What it does | Why Gmail cares |
| --- | --- | --- |
| **SPF** | Lists the servers allowed to send as the domain | Without it, anyone can forge your domain, so nothing from it is trusted |
| **DKIM** | Cryptographically signs each message | Proves the message was not altered and really came from you |
| **DMARC** | Says what to do when SPF or DKIM fails | Its absence is now itself a negative signal |

**If the DNS for aogzim.org.zw is not managed by this cPanel account** — a
registrar, Cloudflare, or another host — cPanel cannot install the records. It
will still show you the values; copy them to wherever the DNS actually lives.
This is the usual reason a domain has SPF and DKIM "configured" in cPanel and
still fails: the records were never published.

A reasonable DMARC record to start with, as a TXT record on
`_dmarc.aogzim.org.zw`:

```
v=DMARC1; p=none; rua=mailto:postmaster@aogzim.org.zw
```

`p=none` monitors without rejecting anything, which is the right setting until
you can see from the reports that SPF and DKIM pass. Tighten to
`p=quarantine` later.

### Checking it worked

Send one message to a Gmail address you control, open it, and use **Show
original**. You want three lines:

```
SPF:   PASS with domain aogzim.org.zw
DKIM:  PASS with domain aogzim.org.zw
DMARC: PASS
```

`aogzim.org.zw` has to be the domain on all three — a PASS against the hosting
provider's domain instead means the message is authenticated as coming from the
host, not from the church, and alignment has failed.

Or send to the address that <https://www.mail-tester.com> gives you; it scores
the message and names what is missing.

### What the application already does

These are the message-level signals, and they are handled in code:

- **Message-ID on the sending domain.** Django builds this from the server's
  own hostname, which on shared hosting is something like
  `server47.hostprovider.com` — unrelated to the From address, and a mismatch
  filters read as suspicious.
- **A plain-text part alongside the HTML.** HTML-only is a signal in itself.
- **`List-Unsubscribe`**, plus a visible line in the footer saying why the
  message arrived and how to stop it. A reader who cannot remember signing up
  is the one who presses "report spam", and one spam report costs more than
  many deliveries earn.
- **No `<style>`, no scripts, no external CSS** in the HTML.

### If it still lands in spam

- **Ask the first few testers to mark it "not spam"** and, better, reply to it.
  Engagement from real recipients is what builds a new domain's reputation, and
  a domain that has never sent mail has none.
- **Send in small batches.** Forty identical messages in one minute from a
  domain with no history looks like exactly what it is.
- **Check the shared IP.** On shared hosting you inherit the reputation of
  everyone else on the server. If SPF, DKIM and DMARC all pass and mail is
  still filtered, this is usually why — and the fix is a dedicated IP or a
  sending service such as Brevo or Mailgun, which the code supports by changing
  `EMAIL_HOST` and friends in `.env`.
