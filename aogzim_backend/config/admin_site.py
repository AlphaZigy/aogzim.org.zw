"""
The system console: /admin.

For the developer, and nobody else. The events team and organisers work in
the portal; this is where the system itself is looked after — every table,
the system's health and its logs.

Three things make it different from a stock Django admin:

- Only a superuser gets in. Staff status alone opens nothing.
- Every model registered here is wrapped in AuditedAdmin, so every change
  needs a reason and lands in the chained audit log.
- Two pages of its own, Health and Logs, linked from the top of the index.
"""

import os
import platform
import re
import shutil
from collections import deque
from datetime import datetime, timedelta
from pathlib import Path

import django
from django.conf import settings
from django.contrib import admin
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.template.response import TemplateResponse
from django.urls import path
from django.utils import timezone

from .admin_audit import AuditedAdmin


class SystemAdminSite(admin.AdminSite):
    site_header = "Mashava Ultra — system console"
    site_title = "Mashava Ultra system console"
    index_title = "Everything in the system"
    index_template = "admin/system_index.html"

    def has_permission(self, request):
        user = request.user
        return user.is_active and user.is_superuser

    def register(self, model_or_iterable, admin_class=None, **options):
        admin_class = admin_class or admin.ModelAdmin
        if not issubclass(admin_class, AuditedAdmin):
            admin_class = type(
                admin_class.__name__,
                (AuditedAdmin, admin_class),
                {"__module__": admin_class.__module__, "__doc__": admin_class.__doc__},
            )
        return super().register(model_or_iterable, admin_class, **options)

    def get_urls(self):
        return [
            path("system/health/", self.admin_view(self.health_view), name="system-health"),
            path("system/logs/", self.admin_view(self.logs_view), name="system-logs"),
            *super().get_urls(),
        ]

    # --- health ---------------------------------------------------------

    def health_view(self, request):
        checks = health_checks()
        context = {
            **self.each_context(request),
            "title": "System health",
            "checks": checks,
            "problems": sum(1 for check in checks if check["state"] == "bad"),
            "warnings": sum(1 for check in checks if check["state"] == "warn"),
            "facts": system_facts(),
        }
        return TemplateResponse(request, "admin/system_health.html", context)

    # --- logs -----------------------------------------------------------

    def logs_view(self, request):
        files = log_files()
        chosen = request.GET.get("file") or (files[0]["name"] if files else "")
        level = request.GET.get("level", "WARNING")
        search = request.GET.get("q", "").strip()
        lines = []
        if chosen in {f["name"] for f in files}:
            lines = read_log(Path(settings.LOG_FILE).parent / chosen, level, search)
        context = {
            **self.each_context(request),
            "title": "System logs",
            "files": files,
            "chosen": chosen,
            "level": level,
            "levels": ["ERROR", "WARNING", "INFO", "ALL"],
            "search": search,
            "lines": lines,
            "log_file": settings.LOG_FILE,
        }
        return TemplateResponse(request, "admin/system_logs.html", context)


# --------------------------------------------------------------- checks ----


def _check(name, state, detail, fix=""):
    return {"name": name, "state": state, "detail": detail, "fix": fix}


def health_checks():
    from audit.chain import verify
    from audit.models import AuditLog

    checks = []

    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        checks.append(_check("Database", "good", f"Answering ({connection.vendor})."))
    except Exception as error:  # noqa: BLE001 - reported, not raised
        checks.append(_check("Database", "bad", f"Not answering: {error}", "Check DATABASE_URL and that the database is up."))
        return checks

    try:
        executor = MigrationExecutor(connection)
        pending = executor.migration_plan(executor.loader.graph.leaf_nodes())
        if pending:
            names = ", ".join(f"{m.app_label}.{m.name}" for m, _ in pending[:5])
            checks.append(_check("Migrations", "bad", f"{len(pending)} not applied: {names}", "Run: python manage.py migrate"))
        else:
            checks.append(_check("Migrations", "good", "All applied."))
    except Exception as error:  # noqa: BLE001
        checks.append(_check("Migrations", "warn", f"Could not check: {error}"))

    verdict = verify()
    if verdict.ok:
        checks.append(_check("Audit log chain", "good", verdict.sentence()))
    else:
        checks.append(_check(
            "Audit log chain", "bad", verdict.sentence(),
            "An entry was altered or removed outside the application. Do not repair it: "
            "keep the database as it is, tell the events team, and compare with the emailed seals.",
        ))

    last_seal = AuditLog.objects.filter(action="audit.seal").order_by("-seq").first()
    if not settings.AUDIT_SEAL_EMAILS:
        checks.append(_check(
            "Daily seal", "warn", "Nobody receives the daily seal.",
            "Set AUDIT_SEAL_EMAILS (the treasurer and an events team member) and run "
            "python manage.py audit_seal daily from cron.",
        ))
    elif last_seal is None or last_seal.created_at < timezone.now() - timedelta(days=2):
        when = f"last sent {last_seal.created_at:%d %b %Y}" if last_seal else "never sent"
        checks.append(_check("Daily seal", "warn", f"The seal is {when}.", "Check the cron job: python manage.py audit_seal"))
    else:
        checks.append(_check("Daily seal", "good", f"Last sent {timezone.localtime(last_seal.created_at):%d %b %Y %H:%M}, entry #{last_seal.seq}."))

    if settings.AUDIT_CHAIN_KEY == settings.SECRET_KEY:
        checks.append(_check(
            "Audit chain key", "warn", "Uses SECRET_KEY.",
            "Set AUDIT_CHAIN_KEY to its own value — the current SECRET_KEY — and never change it, "
            "so SECRET_KEY can be rotated without breaking the chain.",
        ))
    else:
        checks.append(_check("Audit chain key", "good", "Set separately from SECRET_KEY."))

    checks.append(
        _check("Debug mode", "bad", "On: error pages show settings and code.", "Set DEBUG=False.")
        if settings.DEBUG else _check("Debug mode", "good", "Off.")
    )

    email = settings.EMAIL_BACKEND.rsplit(".", 1)[-1]
    if "smtp" in settings.EMAIL_BACKEND.lower():
        checks.append(_check("Email", "good", f"Sending through {settings.EMAIL_HOST}."))
    else:
        checks.append(_check("Email", "warn", f"Not sending ({email}): invitations and seals are only printed.", "Set EMAIL_ENABLED and the EMAIL_* settings."))

    from common.backups import health as backup_health

    for name, state, detail, fix in backup_health():
        checks.append(_check(name, state, detail, fix))

    try:
        usage = shutil.disk_usage(settings.BASE_DIR)
        free_gb = usage.free / 1024**3
        share = usage.free / usage.total
        state = "bad" if free_gb < 0.5 else "warn" if share < 0.1 else "good"
        checks.append(_check("Disk space", state, f"{free_gb:.1f} GB free ({share:.0%})."))
    except OSError as error:
        checks.append(_check("Disk space", "warn", f"Could not check: {error}"))

    if settings.LOG_FILE:
        errors = sum(1 for line in tail(Path(settings.LOG_FILE), 2000) if " ERROR " in line or " CRITICAL " in line)
        checks.append(_check(
            "Recent errors", "warn" if errors else "good",
            f"{errors} error line(s) in the latest log." if errors else "None in the latest log.",
            "See Logs." if errors else "",
        ))
    else:
        checks.append(_check("Log file", "warn", "Not writable, so only Passenger's stderr.log has errors.", "Make LOG_DIR writable."))

    return checks


def system_facts():
    from accounts.models import User
    from audit.models import AuditLog
    from events.models import Event
    from payments.models import Payment
    from registrations.models import Registration

    db = settings.DATABASES["default"]
    size = ""
    if db["ENGINE"].endswith("sqlite3"):
        try:
            size = f"{os.path.getsize(db['NAME']) / 1024**2:.1f} MB"
        except OSError:
            pass
    return [
        ("Server time", timezone.localtime().strftime("%d %b %Y %H:%M:%S %Z")),
        ("Python", platform.python_version()),
        ("Django", django.get_version()),
        ("Database", f"{connection.vendor} {size}".strip()),
        ("People with accounts", f"{User.objects.filter(is_active=True).count():,} active"),
        ("Events", f"{Event.objects.count():,}"),
        ("Registrations", f"{Registration.objects.count():,}"),
        ("Payments", f"{Payment.objects.count():,}"),
        ("Audit entries", f"{AuditLog.objects.count():,}"),
    ]


# ----------------------------------------------------------------- logs ----

_LEVEL_ORDER = {"DEBUG": 0, "INFO": 1, "WARNING": 2, "ERROR": 3, "CRITICAL": 4}
_LINE = re.compile(r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d+ (DEBUG|INFO|WARNING|ERROR|CRITICAL) ")


def log_files():
    if not settings.LOG_FILE:
        return []
    base = Path(settings.LOG_FILE)
    found = []
    for candidate in [base, *(base.with_name(f"{base.name}.{n}") for n in range(1, 10))]:
        if candidate.exists():
            stat = candidate.stat()
            found.append({
                "name": candidate.name,
                "size": f"{stat.st_size / 1024:.0f} KB",
                "modified": datetime.fromtimestamp(stat.st_mtime, tz=timezone.get_current_timezone()),
            })
    return found


def tail(path, count):
    """The last `count` lines, without reading a large file into memory."""
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            return list(deque(handle, maxlen=count))
    except OSError:
        return []


def read_log(path, level, search, limit=500):
    """
    Newest first. A traceback's lines belong to the entry above them, so they
    are kept with it and filtered as one.
    """
    entries = []
    for line in tail(path, 5000):
        match = _LINE.match(line)
        if match or not entries:
            entries.append({"level": match.group(1) if match else "", "text": line.rstrip("\n")})
        else:
            entries[-1]["text"] += "\n" + line.rstrip("\n")

    floor = _LEVEL_ORDER.get(level, 0) if level != "ALL" else -1
    needle = search.lower()
    chosen = [
        entry for entry in entries
        if _LEVEL_ORDER.get(entry["level"], 1) >= floor and (not needle or needle in entry["text"].lower())
    ]
    return list(reversed(chosen))[:limit]
