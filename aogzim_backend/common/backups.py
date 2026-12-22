"""
Backups that are known to work.

    python manage.py backup_data      daily, from cron
    python manage.py check_backup     weekly, from cron

**backup_data** writes every record to `BACKUP_DIR` as compressed JSON — the
same format whatever the database is, so a SQLite backup restores into MySQL
and back — with a manifest beside it: a SHA-256 of the file, the number of
rows in every table, and the audit log's newest entry and hash. Older backups
beyond `BACKUP_KEEP` are removed.

**check_backup** proves the newest one can be restored. In a separate process,
pointed at a scratch SQLite file, it builds an empty database, loads the
backup, and counts every table and re-checks the audit chain. The counts must
match the manifest exactly and the chain must be intact, or the check fails
loudly. A backup nobody has restored is a hope, not a backup.

Both write a status file the health page and `monitor` read, so a backup that
silently stopped is noticed within a day.
"""

import gzip
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.core.management import call_command
from django.utils import timezone

# Not data: rebuilt by `migrate`, or short-lived by design.
EXCLUDE = ["contenttypes", "auth.permission", "sessions", "admin.logentry"]

BACKUP_STATUS = "last-backup.json"
CHECK_STATUS = "last-check.json"


def folder():
    path = Path(settings.BACKUP_DIR)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _models():
    skip = {e for e in EXCLUDE if "." not in e}
    skip_models = {e.lower() for e in EXCLUDE if "." in e}
    for model in apps.get_models():
        meta = model._meta
        if meta.proxy or not meta.managed or meta.app_label in skip:
            continue
        if meta.label_lower in skip_models:
            continue
        yield model


def counts():
    return {model._meta.label_lower: model._base_manager.count() for model in _models()}


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def write_status(name, data):
    (folder() / name).write_text(json.dumps(data, indent=2), encoding="utf-8")


def read_status(name):
    try:
        return json.loads((Path(settings.BACKUP_DIR) / name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def make_backup():
    from audit.chain import verify

    stamp = timezone.localtime().strftime("%Y%m%d-%H%M%S")
    target = folder() / f"aogzim-{stamp}.json.gz"
    partial = target.with_name(target.name + ".part.json.gz")
    before = counts()
    verdict = verify()
    # Written by us, always UTF-8: dumpdata's own `output` uses the server's
    # locale, and on a host set to ASCII the first "→" or "Ndlovu’s" fails it.
    try:
        with gzip.open(partial, "wt", encoding="utf-8") as handle:
            call_command(
                "dumpdata",
                format="fulljson",
                exclude=EXCLUDE,
                natural_foreign=True,
                natural_primary=False,
                use_base_manager=True,
                stdout=handle,
                verbosity=0,
            )
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
    os.replace(partial, target)
    manifest = {
        "file": target.name,
        "made_at": timezone.now().isoformat(),
        "sha256": sha256(target),
        "bytes": target.stat().st_size,
        "database": settings.DATABASES["default"]["ENGINE"].rsplit(".", 1)[-1],
        "counts": before,
        "audit": {"ok": verdict.ok, "head_seq": verdict.head_seq, "head_hash": verdict.head_hash},
    }
    target.with_name(target.name.replace(".json.gz", ".manifest.json")).write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    removed = rotate()
    write_status(BACKUP_STATUS, {**manifest, "removed": removed})
    return manifest


def backups():
    return sorted(folder().glob("aogzim-*.json.gz"), reverse=True)


def rotate():
    keep = max(1, settings.BACKUP_KEEP)
    removed = []
    for old in backups()[keep:]:
        manifest = old.with_name(old.name.replace(".json.gz", ".manifest.json"))
        old.unlink(missing_ok=True)
        manifest.unlink(missing_ok=True)
        removed.append(old.name)
    return removed


def check_backup(path=None):
    """Restores a backup into a scratch database and compares. Returns the result dict."""
    path = Path(path) if path else (backups()[0] if backups() else None)
    result = {"checked_at": timezone.now().isoformat(), "file": path.name if path else None, "ok": False}
    if path is None:
        result["problem"] = "There is no backup to check."
        write_status(CHECK_STATUS, result)
        return result
    manifest_path = path.with_name(path.name.replace(".json.gz", ".manifest.json"))
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        result["problem"] = "The backup has no readable manifest."
        write_status(CHECK_STATUS, result)
        return result
    if sha256(path) != manifest["sha256"]:
        result["problem"] = "The backup file does not match its checksum: it has been damaged or changed."
        write_status(CHECK_STATUS, result)
        return result
    try:
        with gzip.open(path, "rb") as handle:
            while handle.read(1 << 20):
                pass
    except (OSError, EOFError) as error:
        result["problem"] = f"The backup cannot be decompressed: {error}"
        write_status(CHECK_STATUS, result)
        return result

    manage = Path(settings.BASE_DIR) / "manage.py"
    with tempfile.TemporaryDirectory(prefix="aogzim-restore-") as scratch:
        db = Path(scratch) / "restore.sqlite3"
        env = {**os.environ, "DATABASE_URL": f"sqlite:///{db.as_posix()}", "LOG_DIR": scratch}

        def run(*args):
            return subprocess.run(
                [sys.executable, str(manage), *args], env=env, capture_output=True, text=True,
                timeout=3600, cwd=str(settings.BASE_DIR),
            )

        for step in (["migrate", "--noinput", "-v", "0"], ["flush", "--noinput", "-v", "0"],
                     ["loaddata", str(path), "-v", "0"]):
            done = run(*step)
            if done.returncode != 0:
                result["problem"] = f"Restoring failed at “{step[0]}”: {(done.stderr or done.stdout)[-800:]}"
                write_status(CHECK_STATUS, result)
                return result
        done = run("check_backup", "--inside")
        if done.returncode != 0:
            result["problem"] = f"Counting the restored data failed: {(done.stderr or done.stdout)[-800:]}"
            write_status(CHECK_STATUS, result)
            return result
        restored = json.loads(done.stdout.strip().splitlines()[-1])

    differences = {
        label: {"backup": count, "restored": restored["counts"].get(label)}
        for label, count in manifest["counts"].items()
        if restored["counts"].get(label) != count
    }
    audit_matches = (
        restored["audit"]["ok"]
        and restored["audit"]["head_seq"] == manifest["audit"]["head_seq"]
        and restored["audit"]["head_hash"] == manifest["audit"]["head_hash"]
    )
    rows = sum(manifest["counts"].values())
    result.update({
        "made_at": manifest["made_at"],
        "rows": rows,
        "tables": len(manifest["counts"]),
        "differences": differences,
        "audit_ok": audit_matches,
        "audit": {"backup": manifest["audit"], "restored": restored["audit"]},
        "ok": not differences and audit_matches,
    })
    if differences:
        result["problem"] = f"{len(differences)} table(s) restored with a different number of rows."
    elif not audit_matches:
        result["problem"] = "The restored audit log does not end on the same entry and hash."
    write_status(CHECK_STATUS, result)
    return result


def restored_facts():
    """Run inside the scratch database: what was restored."""
    from audit.chain import verify

    verdict = verify()
    return {
        "counts": counts(),
        "audit": {"ok": verdict.ok, "head_seq": verdict.head_seq, "head_hash": verdict.head_hash},
    }


def health():
    """Two health-page checks: is there a recent backup, and was one restored lately."""
    from datetime import datetime, timedelta

    checks = []
    made = read_status(BACKUP_STATUS)
    now = timezone.now()
    if not made:
        checks.append(("Backups", "bad", "No backup has been made.",
                       "Run python manage.py backup_data daily from cron, and copy BACKUP_DIR off the server."))
    else:
        when = datetime.fromisoformat(made["made_at"])
        age = now - when
        state = "good" if age < timedelta(hours=26) else "warn" if age < timedelta(days=3) else "bad"
        checks.append(("Backups", state,
                       f"Last made {timezone.localtime(when):%d %b %Y %H:%M} "
                       f"({made['bytes'] / 1024**2:.1f} MB, {sum(made['counts'].values()):,} rows).",
                       "" if state == "good" else "Check the backup_data cron job."))
    checked = read_status(CHECK_STATUS)
    if not checked:
        checks.append(("Restore test", "warn", "No backup has been test-restored yet.",
                       "Run python manage.py check_backup weekly from cron."))
    elif not checked.get("ok"):
        checks.append(("Restore test", "bad", checked.get("problem", "The last restore test failed."),
                       "Make a fresh backup and check it; if it fails again, investigate before relying on it."))
    else:
        when = datetime.fromisoformat(checked["checked_at"])
        state = "good" if now - when < timedelta(days=8) else "warn"
        checks.append(("Restore test", state,
                       f"{checked['file']} restored on {timezone.localtime(when):%d %b %Y}: "
                       f"{checked['rows']:,} rows in {checked['tables']} tables match, audit chain intact.",
                       "" if state == "good" else "Check the check_backup cron job."))
    return checks
