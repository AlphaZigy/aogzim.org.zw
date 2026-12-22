"""
Django settings for the aogzim.org.zw backend.

Everything that differs between a laptop and the live site is read from the
environment, so the same code deploys unchanged. Copy `.env.example` to `.env`
and fill it in; `.env` is never committed.
"""

import sys
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(
    DEBUG=(bool, False),
    ALLOWED_HOSTS=(list, []),
    CORS_ALLOWED_ORIGINS=(list, []),
    EMAIL_ENABLED=(bool, False),
    EMAIL_PORT=(int, 587),
    EMAIL_USE_TLS=(bool, True),
    EMAIL_USE_SSL=(bool, False),
    NOTIFY_EMAILS=(list, []),
    HYMNAL_DB_PATH=(str, str(BASE_DIR.parent / "aog_hymns" / "assets" / "content" / "hymnal.db")),
    URL_PREFIX=(str, "api/"),
    TRUST_PROXY_SSL_HEADER=(bool, False),
    SECURE_SSL_REDIRECT=(bool, True),
    MEDIA_ROOT=(str, str(BASE_DIR / "media")),
    SITE_URL=(str, "https://www.aogzim.org.zw"),
    TWILIO_VALIDATE_SIGNATURE=(bool, True),
    PLAY_TESTING_URL=(str, "https://play.google.com/apps/testing/com.aogzimbabwe.hymnal"),
)

environ.Env.read_env(BASE_DIR / ".env")

# SECURITY: no default. A missing key must stop the server, not silently ship a
# well-known one — the generated settings this replaced had the key in the file.
SECRET_KEY = env("SECRET_KEY")
DEBUG = env("DEBUG")
ALLOWED_HOSTS = env("ALLOWED_HOSTS")

if DEBUG and not ALLOWED_HOSTS:
    ALLOWED_HOSTS = ["localhost", "127.0.0.1", "[::1]"]


# Application definition

INSTALLED_APPS = [
    # Django's admin as the system console: superusers only, every change
    # audited with a reason, plus health and log pages. See config/admin_site.py.
    "config.apps.SystemAdminConfig",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    # Only abstract models live here, so it adds no migrations — it is listed
    # so Django finds its shared management commands.
    "common",
    "hymnal",
    "messaging",
    # Mashava Ultra-REG. Ordered the way they depend on each other: identity
    # first, then the church structure everything is reported against, then
    # events and the people registering for them.
    "accounts",
    "org",
    "events",
    "registrations",
    "payments",
    "checkin",
    "finance",
    "logistics",
    "programme",
    "directory",
    "audit",
]

# Email is the credential; there is no username to invent or forget. This can
# only be set on an empty database, which is why it was settled before the
# event module's first migration.
AUTH_USER_MODEL = "accounts.User"

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"


# Database — DATABASE_URL if given, otherwise SQLite beside the project.
DATABASES = {
    "default": env.db_url(
        "DATABASE_URL",
        default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
    )
}

if DATABASES["default"]["ENGINE"].endswith("mysql"):
    # cPanel's MySQL defaults are not what this project assumes.
    #
    # utf8mb4 because utf8 in MySQL is three bytes and cannot store an emoji —
    # which people put in names and notes, and which would otherwise raise at
    # the moment someone registers rather than when the column was created.
    #
    # STRICT_TRANS_TABLES because without it MySQL truncates oversized values
    # and turns an invalid date into 0000-00-00 with a warning nobody reads.
    # Silent data loss is worse than a failed save.
    DATABASES["default"].setdefault("OPTIONS", {})
    DATABASES["default"]["OPTIONS"].update(
        {
            "charset": "utf8mb4",
            "init_command": "SET sql_mode='STRICT_TRANS_TABLES'",
        }
    )
    DATABASES["default"].setdefault("CONN_MAX_AGE", 60)


AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]


LANGUAGE_CODE = "en-us"
TIME_ZONE = "Africa/Harare"
USE_I18N = True
USE_TZ = True


# Static files — WhiteNoise serves the admin's own CSS in production, so the
# admin works without any web-server configuration beyond the WSGI mount.
#
# The storage backend is ours only to soften what happens when `collectstatic`
# has not run: unhashed URLs and an unstyled admin, rather than a 500 on every
# admin page. See config/storage.py.
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "config.storage.ForgivingManifestStaticFilesStorage"},
}

MEDIA_URL = "media/"
MEDIA_ROOT = env("MEDIA_ROOT")

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# ---------------------------------------------------------------- API ----

# Where this project sits under its host.
#
# On its own subdomain (api.aogzim.org.zw) the app is the whole site, so the
# prefix is empty and the endpoints are /hymnal/… . Locally it is served from
# the same origin as the Vite dev server, which proxies /api — so the default
# keeps that one path working in both places.
URL_PREFIX = env("URL_PREFIX").strip("/")
URL_PREFIX = f"{URL_PREFIX}/" if URL_PREFIX else ""


REST_FRAMEWORK = {
    # Bearer tokens issued after 2FA. Session authentication is deliberately
    # absent: the portal is a separate origin from the Django admin, and
    # accepting the admin's session cookie there would make every API endpoint
    # reachable by cross-site request from a logged-in administrator's browser.
    "DEFAULT_AUTHENTICATION_CLASSES": ["accounts.api.TokenAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.ScopedRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {
        # Public, unauthenticated writes. Generous enough for a family sharing
        # one phone connection, tight enough that a script gets bored.
        "submit": "20/hour",
        "lookup": "60/hour",
        # Sign-in. Six digits is 1,000,000 guesses; this plus the five-attempt
        # limit on each challenge is what keeps that out of reach.
        #
        # Three buckets rather than one, because these are keyed by IP and a
        # church office or a registration desk is a dozen people behind a
        # single address. Sharing one allowance meant a couple of mistyped
        # codes could leave a colleague unable to reach the login form at all.
        "auth": "12/hour",
        # Five attempts per challenge, and a chain may run to four challenges.
        "auth-verify": "24/hour",
        # Below MAX_RESENDS times the login allowance on purpose: the per-chain
        # ceiling is the real limit, this only stops a script hammering it.
        "auth-resend": "8/hour",
    },
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"]
    + (["rest_framework.renderers.BrowsableAPIRenderer"] if DEBUG else []),
    "UNAUTHENTICATED_USER": None,
    # Closed books refuse changes at the model level; this turns that refusal
    # into a 409 the portal can show (events/locks.py).
    "EXCEPTION_HANDLER": "events.locks.exception_handler",
}

# In production the SPA and the API share an origin, so this stays empty. It is
# the Vite dev server (http://localhost:5173) that needs to be listed.
CORS_ALLOWED_ORIGINS = env("CORS_ALLOWED_ORIGINS")
# Downloads name their file; the browser may read that name across origins.
CORS_EXPOSE_HEADERS = ["Content-Disposition"]


# -------------------------------------------------------------- email ----

if env("EMAIL_ENABLED"):
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    EMAIL_HOST = env("EMAIL_HOST")
    EMAIL_PORT = env("EMAIL_PORT")
    EMAIL_HOST_USER = env("EMAIL_HOST_USER")
    EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD")

    # Implicit SSL (usually port 465) or STARTTLS (usually 587). cPanel mail
    # commonly wants the former. Django refuses to start if both are on, so
    # SSL wins when it is asked for rather than letting that become a crash.
    EMAIL_USE_SSL = env("EMAIL_USE_SSL")
    EMAIL_USE_TLS = False if EMAIL_USE_SSL else env("EMAIL_USE_TLS")

else:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

# Given a default rather than required: a missing From address is a wrong
# sender, which is worth fixing — but it must not be an ImproperlyConfigured
# that takes every page down, mail-related or not.
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="info@aogzim.org.zw")

# Where "a new submission arrived" notices go. Empty means nobody is notified.
NOTIFY_EMAILS = env("NOTIFY_EMAILS")

# ---------------------------------------------------------------------------
# Who each kind of message comes from.
#
# One mailbox for everything means a tester replying to an invitation lands in
# the same place as a contact-form notice. These are addressed by purpose so
# each can point at the right inbox; anything left empty falls back to
# DEFAULT_FROM_EMAIL, so nothing breaks by not setting them.
EMAIL_SENDERS = {
    # Testers reply to these asking for help installing — support handles that.
    "invitation": env("INVITATION_FROM_EMAIL", default=""),
    # Account and sign-in messages. Nothing sends these yet; the entry is here
    # so adding them later is configuration, not a code change.
    "security": env("SECURITY_FROM_EMAIL", default=""),
    # "A form was submitted" notices, which go to staff rather than the public.
    "notification": env("NOTIFY_FROM_EMAIL", default=""),
}

# Where a reply goes when the sending address is a no-reply box.
EMAIL_REPLY_TO = {
    "invitation": env("INVITATION_REPLY_TO", default=""),
}


# ------------------------------------------------------------- hymnal ----

# Used by the tester invitation email. Both are settings rather than literals
# in the template so the Play link can change — a new package name, or a move
# from closed to open testing — without editing HTML.
SITE_URL = env("SITE_URL").rstrip("/")
PLAY_TESTING_URL = env("PLAY_TESTING_URL")

# Whether signing up as a tester sends the invitation straight away, by email
# and WhatsApp, instead of waiting for somebody to run the admin action.
#
# On by default because the alternative is a tester who volunteered on Friday
# evening hearing nothing until Monday. The switch exists for the case where
# the tester list has to be curated by hand — a limited number of Play slots,
# say — and for turning the sending off while testing something else.
AUTO_INVITE_TESTERS = env.bool("AUTO_INVITE_TESTERS", default=True)

# Run deferred work on the request thread instead of a background one.
#
# Forced on under `manage.py test`: a test that starts a thread and then has to
# sleep and hope is a test that passes on a fast machine and fails on a slow
# one. Never set this in production — it puts an SMTP handshake and a Twilio
# call back on the critical path of a form submission.
BACKGROUND_TASKS_INLINE = env.bool(
    "BACKGROUND_TASKS_INLINE", default=False
) or ("test" in sys.argv)


# The SQLite database that `npm run content:build` produces in the hymnal app.
# `import_hymns` reads it so the website never re-implements the verse parser.
HYMNAL_DB_PATH = env("HYMNAL_DB_PATH")


# ------------------------------------------------- organiser sign-in ----

# How long an emailed 2FA code is good for. Long enough to fetch a phone from
# another room, short enough that a code left open in a mailbox goes stale.
TWO_FACTOR_CODE_MINUTES = env.int("TWO_FACTOR_CODE_MINUTES", default=10)

# How long one sign-in may keep asking for fresh codes, in minutes, counted
# from the moment the password was entered.
#
# An expired code has to be replaceable — otherwise the only way out is to type
# the password again. But a challenge id that could be exchanged for a new code
# indefinitely would be a password-free way back into the mailbox, so the chain
# gets a deadline as well as a count (LoginChallenge.MAX_RESENDS).
TWO_FACTOR_CHAIN_MINUTES = env.int("TWO_FACTOR_CHAIN_MINUTES", default=30)

# How long a browser stays trusted after passing the second factor, in days.
#
# The password is still required on every sign-in; this is only how long the
# emailed *code* is skipped on a device that has already proved itself. Rolling
# — each sign-in pushes it out again — so a daily user is never re-challenged
# and a laptop untouched for a month is.
#
# Set it to 0 to require a code every single time.
TRUSTED_DEVICE_DAYS = env.int("TRUSTED_DEVICE_DAYS", default=30)

# How long a signed-in session lasts before the password is asked for again.
# A working day, so an organiser at a registration desk is not signed out
# mid-queue, and an unattended laptop is not signed in tomorrow.
AUTH_TOKEN_HOURS = env.int("AUTH_TOKEN_HOURS", default=12)


# ------------------------------------------------------------ payments ----

# Paynow — EcoCash, OneMoney, ZIPIT and cards, which between them is what
# members in Zimbabwe actually have.
#
# The events portal, where invitation links point. One setting rather than a
# hostname in the email, so a preview deployment invites people to itself.
PORTAL_URL = env("PORTAL_URL", default="https://events.aogzim.org.zw").rstrip("/")

# How long an organiser invitation stays usable. A week covers somebody who
# only checks email on Sundays; much longer and a forgotten link in an old
# inbox becomes a way into the system.
INVITATION_DAYS = env.int("INVITATION_DAYS", default=7)

# The tenders an event's money is counted in — what goes into the collection
# bag and what suppliers are paid in. Totals are kept per tender and never
# converted. Add one here (code:Label, comma separated) and it appears on
# every form.
FINANCE_TENDERS = [
    tuple(pair.split(":", 1))
    for pair in env.list(
        "FINANCE_TENDERS",
        default=["USD:US dollars", "ZAR:Rand", "ZWG:ZiG"],
    )
]

# Church money is counted by two. With this on, whoever records a collection
# cannot verify it and whoever proposes a budget line cannot approve it.
FINANCE_TWO_PERSON = env.bool("FINANCE_TWO_PERSON", default=True)


# ------------------------------------------------------------- audit ----

# The audit log is a chain: every entry carries a keyed hash of itself and of
# the entry before it, so an entry altered or removed afterwards — through the
# admin, a script or the database directly — breaks the chain at that point.
#
# The key must stay the same for the life of the database. It defaults to
# SECRET_KEY so a new installation works, but set it separately in production:
# SECRET_KEY may need rotating one day, and rotating the chain key would make
# every earlier entry fail its check.
# `or`: an empty `AUDIT_CHAIN_KEY=` line is "not set", never an empty key.
AUDIT_CHAIN_KEY = env("AUDIT_CHAIN_KEY", default="") or SECRET_KEY

# Who receives the daily seal: the latest entry's number and hash, sent off the
# server. A copy held in somebody's inbox is what proves, later, that the log
# was not rewritten from the start by someone holding the key. The treasurer
# and an events team member are the right people; empty means none are sent.
AUDIT_SEAL_EMAILS = [a.strip() for a in env.list("AUDIT_SEAL_EMAILS", default=[]) if a.strip()]

# Backups (common/backups.py): `backup_data` writes a compressed, checksummed
# copy of every record here, and `check_backup` restores the latest into a
# scratch database to prove it can be. Outside public_html, and copied off the
# server too — a backup on the same disk as the data is not a backup.
BACKUP_DIR = env("BACKUP_DIR", default=str(BASE_DIR / "backups"))
BACKUP_KEEP = env.int("BACKUP_KEEP", default=14)
# JSON that keeps datetimes to the microsecond, which the audit hashes need.
SERIALIZATION_MODULES = {"fulljson": "common.fulljson"}

# Who `monitor` emails when something goes wrong, and when it is put right:
# the developer first. Empty falls back to the seal recipients.
MONITOR_EMAILS = [a.strip() for a in env.list("MONITOR_EMAILS", default=[]) if a.strip()]

# Leave the credentials empty and online payment simply reports that it is not
# set up; registration, cash and everything else carry on working.
PAYNOW_INTEGRATION_ID = env("PAYNOW_INTEGRATION_ID", default="")
PAYNOW_INTEGRATION_KEY = env("PAYNOW_INTEGRATION_KEY", default="")

# Where Paynow sends the member back to, and where it posts the result.
#
# The result URL is the one that matters: it is how a payment settles when the
# member closes the browser, and it must be reachable from the internet. The
# return URL is a convenience for the person.
PAYNOW_RETURN_URL = env(
    "PAYNOW_RETURN_URL", default="https://events.aogzim.org.zw/pay/return"
)
PAYNOW_RESULT_URL = env(
    "PAYNOW_RESULT_URL", default="https://api.aogzim.org.zw/payments/webhook/paynow/"
)


# ----------------------------------------------------------- WhatsApp ----

# Twilio, used to send the tester invitation over WhatsApp as well as email.
# Leave the credentials empty and the WhatsApp actions simply say it is not
# configured rather than failing at send time.
TWILIO_ACCOUNT_SID = env("TWILIO_ACCOUNT_SID", default="")
TWILIO_AUTH_TOKEN = env("TWILIO_AUTH_TOKEN", default="")

# The sender, with the whatsapp: prefix — the sandbox number while testing,
# your approved WhatsApp sender in production.
TWILIO_WHATSAPP_FROM = env("TWILIO_WHATSAPP_FROM", default="")

# An approved WhatsApp content template. Set this once Meta has approved one:
# outside a 24-hour window opened by the recipient messaging first, freeform
# messages are refused and only a template gets through.
TWILIO_CONTENT_SID = env("TWILIO_CONTENT_SID", default="")

# Which placeholder in that template gets which fact, as {"position": "field"}.
#
# A Text template needs the link in the body, so it uses both. A Card or
# Call-to-action template carries the link in its button — the Play URL never
# changes, so it is static there — and needs only the name. Sending a variable
# the template does not have is Twilio error 63015, which is why this is
# configuration rather than a fixed pair.
#
# Fields available: name, full_name, play_url, site_url, email.
TWILIO_CONTENT_VARIABLES = env(
    "TWILIO_CONTENT_VARIABLES", default='{"1": "name", "2": "play_url"}'
)

# The webhook is public, so incoming calls are checked against Twilio's
# signature. Only turn this off to debug locally.
TWILIO_VALIDATE_SIGNATURE = env("TWILIO_VALIDATE_SIGNATURE")

# The exact public URL Twilio calls. Behind Passenger the scheme and host
# Django reconstructs may differ from the one Twilio signed, which makes a
# valid signature look invalid.
TWILIO_WEBHOOK_URL = env("TWILIO_WEBHOOK_URL", default="")

# Where Twilio reports what became of each message. Without it a send that
# WhatsApp later refuses looks, from here, exactly like one that arrived.
TWILIO_STATUS_CALLBACK_URL = env("TWILIO_STATUS_CALLBACK_URL", default="")


# ----------------------------------------------------------- security ----

if not DEBUG:
    # Passenger and mod_wsgi hand Django the real scheme, so the redirect works
    # on its own. Turn this off if the host terminates TLS somewhere that does
    # not, and you find yourself in a redirect loop.
    SECURE_SSL_REDIRECT = env("SECURE_SSL_REDIRECT")

    # Only behind a proxy that sets the header *and* strips any the client
    # sent. Trusting it otherwise lets anyone claim their request was secure by
    # adding a header, which is why this is off unless asked for.
    if env("TRUST_PROXY_SSL_HEADER"):
        SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    X_FRAME_OPTIONS = "DENY"
    CSRF_TRUSTED_ORIGINS = [f"https://{host}" for host in ALLOWED_HOSTS if host and "*" not in host]


# ---------------------------------------------------------- logging ----

# Where a 500 goes.
#
# Django's default configuration sends unhandled exceptions to `mail_admins`
# and nowhere else, and `ADMINS` is empty — so on the live site a crash
# produced a bare "Server Error (500)" page and left no trace anywhere. The
# traceback was being written to a handler with no recipients.
#
# stderr is the one destination that always works here: Passenger captures it
# into `stderr.log` in the app root, so `tail` on that file is enough to read a
# crash. A rotating file is added on top when `LOG_DIR` is writable, because
# stderr.log is truncated on restart and a crash often prompts one.

LOG_LEVEL = env("LOG_LEVEL", default="INFO")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "detailed": {
            "format": "{asctime} {levelname} {name} {message}",
            "style": "{",
        },
    },
    "handlers": {
        "stderr": {
            "class": "logging.StreamHandler",
            "formatter": "detailed",
        },
    },
    "loggers": {
        # The traceback for any unhandled exception in a view.
        "django.request": {
            "handlers": ["stderr"],
            "level": "ERROR",
            "propagate": False,
        },
        "django": {"handlers": ["stderr"], "level": LOG_LEVEL},
        # This project's own modules, which log sign-in failures and delivery
        # problems worth seeing in the same place.
        "accounts": {"handlers": ["stderr"], "level": LOG_LEVEL, "propagate": False},
        "events": {"handlers": ["stderr"], "level": LOG_LEVEL, "propagate": False},
        "payments": {"handlers": ["stderr"], "level": LOG_LEVEL, "propagate": False},
        "registrations": {"handlers": ["stderr"], "level": LOG_LEVEL, "propagate": False},
        "messaging": {"handlers": ["stderr"], "level": LOG_LEVEL, "propagate": False},
        "hymnal": {"handlers": ["stderr"], "level": LOG_LEVEL, "propagate": False},
        "common": {"handlers": ["stderr"], "level": LOG_LEVEL, "propagate": False},
        "checkin": {"handlers": ["stderr"], "level": LOG_LEVEL, "propagate": False},
        "finance": {"handlers": ["stderr"], "level": LOG_LEVEL, "propagate": False},
        "logistics": {"handlers": ["stderr"], "level": LOG_LEVEL, "propagate": False},
        "programme": {"handlers": ["stderr"], "level": LOG_LEVEL, "propagate": False},
        "org": {"handlers": ["stderr"], "level": LOG_LEVEL, "propagate": False},
        "audit": {"handlers": ["stderr"], "level": LOG_LEVEL, "propagate": False},
        "config": {"handlers": ["stderr"], "level": LOG_LEVEL, "propagate": False},
    },
}

# The file the system console's Logs page reads. None when it cannot be
# written, and the page says so rather than showing nothing.
LOG_FILE = None

# The file half, added only if it can actually be written. A logging handler
# that cannot open its file raises during setup and takes the whole site down —
# which would be a poor way to improve error reporting.
_log_dir = env("LOG_DIR", default=str(BASE_DIR / "logs"))
try:
    Path(_log_dir).mkdir(parents=True, exist_ok=True)
    _probe = Path(_log_dir) / ".write-test"
    _probe.touch()
    _probe.unlink()
except OSError:
    pass
else:
    LOG_FILE = str(Path(_log_dir) / "django.log")
    LOGGING["handlers"]["file"] = {
        "class": "logging.handlers.RotatingFileHandler",
        "filename": LOG_FILE,
        "maxBytes": 5 * 1024 * 1024,
        "backupCount": 3,
        "formatter": "detailed",
        "encoding": "utf-8",
    }
    for _logger in LOGGING["loggers"].values():
        _logger["handlers"].append("file")
