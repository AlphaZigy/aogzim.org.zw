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

---

## 1. Replace the starter project

`django-admin startproject config .` created its own `config/` and `manage.py`.
Those are placeholders — **this project's files replace them**. Upload the
contents of `aogzim_backend/` to `/home/aogzimorg/api`, overwriting:

```
config/          manage.py           passenger_wsgi.py
common/          requirements.txt    hymnal/  events/
```

Do **not** upload: `.venv*/`, `db.sqlite3`, `.env`, `staticfiles/`,
`__pycache__/`. The `.gitignore` already lists them.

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
CORS_ALLOWED_ORIGINS=https://www.aogzim.org.zw,https://aogzim.org.zw
```

`CORS_ALLOWED_ORIGINS` is not optional now. The website and the API are on
different hosts, so every call from a browser is cross-origin; if the site's
address is missing here the browser blocks the lot and the pages just show
"we could not reach the server".

`.env` and `db.sqlite3` sit in `/home/aogzimorg/api`, which is outside
`public_html` — nothing there is reachable over the web.

## 4. The hymnal database

`import_hymns` needs the file the hymns app builds. On your machine:

```bash
cd aog_hymns && npm run content:build
```

then upload `assets/content/hymnal.db` to `/home/aogzimorg/api/content/hymnal.db`
(matching `HYMNAL_DB_PATH` in `.env`).

Re-upload and re-run `import_hymns` after every hymn correction you apply.

## 5. Migrate and start

```bash
python manage.py migrate
python manage.py collectstatic --noinput      # the admin's own CSS
python manage.py import_hymns                 # expect 170 songs, 786 verses
python manage.py createsuperuser
```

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

## 7. Check it

```bash
curl -s -o /dev/null -w '%{http_code}\n' https://api.aogzim.org.zw/hymnal/hymns/   # 200
curl -s -o /dev/null -w '%{http_code}\n' https://api.aogzim.org.zw/admin/          # 302
```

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

**Admin has no styling.** `collectstatic` has not run, or was run before a code
change. Re-run it and restart.

**500 with nothing useful.** Passenger writes to `stderr.log` in the app root.
Set `DEBUG=True` briefly *only* if the site is not yet public.

**Database locked.** SQLite on shared hosting can be fussy under concurrent
writes. The volumes here are small enough that it is fine, but if it starts
appearing, create a MySQL database in cPanel, `pip install PyMySQL`, and set
`DATABASE_URL=mysql://user:password@localhost/dbname`.

## Backups

`db.sqlite3` holds every tester sign-up, hymn correction and registration.
It is a single file — copy it somewhere off the server on a schedule:

```bash
cp /home/aogzimorg/api/db.sqlite3 ~/backups/api-$(date +%F).sqlite3
```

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
