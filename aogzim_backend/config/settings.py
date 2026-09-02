"""
Django settings for the aogzim.org.zw backend.

Everything that differs between a laptop and the live site is read from the
environment, so the same code deploys unchanged. Copy `.env.example` to `.env`
and fill it in; `.env` is never committed.
"""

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
    "django.contrib.admin",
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
    "events",
    "messaging",
]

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
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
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
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.ScopedRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {
        # Public, unauthenticated writes. Generous enough for a family sharing
        # one phone connection, tight enough that a script gets bored.
        "submit": "20/hour",
        "lookup": "60/hour",
    },
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"]
    + (["rest_framework.renderers.BrowsableAPIRenderer"] if DEBUG else []),
    "UNAUTHENTICATED_USER": None,
}

# In production the SPA and the API share an origin, so this stays empty. It is
# the Vite dev server (http://localhost:5173) that needs to be listed.
CORS_ALLOWED_ORIGINS = env("CORS_ALLOWED_ORIGINS")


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


# The SQLite database that `npm run content:build` produces in the hymnal app.
# `import_hymns` reads it so the website never re-implements the verse parser.
HYMNAL_DB_PATH = env("HYMNAL_DB_PATH")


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
