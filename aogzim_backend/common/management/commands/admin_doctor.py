"""
Open every admin page the way a browser would, and say what broke.

A 500 on the live site is deliberately mute: `DEBUG=False` means the page says
nothing, and until the logging configuration landed the traceback had nowhere
to go either. Reading the code cannot settle it, because the causes that
produce this are environmental — static files that were never collected, a
migration that has not run, a MySQL install without timezone tables.

So this asks the running deployment. It signs in as a superuser, requests each
registered model's changelist through Django's own request path against the
real database and the real settings, and prints the traceback for anything that
does not answer 200:

    python manage.py admin_doctor

Only GETs, so it changes nothing.
"""

import traceback

from django.conf import settings
from django.contrib import admin
from django.core.management.base import BaseCommand, CommandError
from django.test import Client

from common.console import use_utf8


class Command(BaseCommand):
    help = "Request every admin page and report the ones that fail"

    def add_arguments(self, parser):
        parser.add_argument(
            "--email",
            default=None,
            help="Superuser to sign in as. Defaults to the first one found.",
        )
        parser.add_argument(
            "--insecure",
            action="store_true",
            help="Request over plain HTTP. Only useful for testing the redirect itself.",
        )

    def handle(self, *args, **options):
        use_utf8(self.stdout, self.stderr)

        from django.contrib.auth import get_user_model

        User = get_user_model()
        if options["email"]:
            user = User.objects.filter(email=options["email"]).first()
            if user is None:
                raise CommandError(f"No user with email {options['email']}")
        else:
            user = User.objects.filter(is_superuser=True, is_active=True).first()
            if user is None:
                raise CommandError("No active superuser to sign in as. Pass --email.")

        host = (settings.ALLOWED_HOSTS or ["localhost"])[0]
        if host in {"*", ""}:
            host = "localhost"

        # raise_request_exception keeps the exception rather than swallowing it
        # into a 500 response, so there is a traceback worth printing.
        client = Client(raise_request_exception=True, headers={"host": host})
        client.force_login(user)

        prefix = settings.URL_PREFIX
        self.stdout.write(f"Signed in as {user.email}; Host: {host}\n")
        self.stdout.write(f"DEBUG={settings.DEBUG}  ENGINE={settings.DATABASES['default']['ENGINE']}\n\n")

        failures = []
        targets = [(f"/{prefix}admin/", "index")]
        for model in sorted(
            admin.site._registry, key=lambda m: (m._meta.app_label, m._meta.model_name)
        ):
            meta = model._meta
            targets.append(
                (f"/{prefix}admin/{meta.app_label}/{meta.model_name}/", f"{meta.app_label}.{meta.model_name}")
            )

        # `secure=True` matters on the live site: SECURE_SSL_REDIRECT is on, and
        # over plain HTTP SecurityMiddleware answers 301 before the view runs —
        # so every page would look broken in an identical, meaningless way.
        secure = not options["insecure"]

        for url, label in targets:
            try:
                response = client.get(url, secure=secure)
            except Exception as error:  # noqa: BLE001 — the whole point
                failures.append((url, label, traceback.format_exc()))
                self.stdout.write(self.style.ERROR(f"  FAIL  {label}"))
                self.stdout.write(f"        {type(error).__name__}: {error}")
                continue

            if response.status_code == 200:
                self.stdout.write(f"  ok    {label}")
                continue

            detail = f"HTTP {response.status_code}"
            if response.status_code in (301, 302):
                # A redirect is not a crash, and saying where it goes is the
                # difference between a diagnosis and another round of guessing.
                detail += f" -> {response.headers.get('Location', '?')}"
            failures.append((url, label, detail))
            self.stdout.write(self.style.WARNING(f"  {response.status_code}   {label}  {detail}"))

        self.stdout.write("")
        if not failures:
            self.stdout.write(self.style.SUCCESS(f"All {len(targets)} admin pages answered 200.\n"))
            return

        self.stdout.write(self.style.ERROR(f"{len(failures)} of {len(targets)} failed:\n"))
        for url, label, detail in failures:
            self.stdout.write(f"\n{'-' * 70}\n{label}  {url}\n{'-' * 70}\n{detail}")
