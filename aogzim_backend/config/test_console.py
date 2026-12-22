"""
The system console at /admin: superusers only, and every change audited.
"""

from django.contrib.auth import get_user_model
from django.test import Client
from django.urls import reverse

from common.factories import priced_event
from common.testing import AdminTestCase


def _request(user):
    from django.test import RequestFactory

    request = RequestFactory().get("/")
    request.user = user
    return request


class ConsoleTests(AdminTestCase):
    def setUp(self):
        super().setUp()
        from logistics.models import StoreItem

        self.event, _categories = priced_event()
        self.item = StoreItem.objects.create(event=self.event, name="Rice", unit="kg")
        self.url = reverse("admin:logistics_storeitem_change", args=[self.item.pk])

    def form(self, **overrides):
        data = {"event": self.event.pk, "name": "Rice", "category": "starches", "unit": "kg",
                "reorder_level": "", "notes": ""}
        data.update(overrides)
        return data

    def entries(self, action):
        from audit.models import AuditLog

        return list(AuditLog.objects.filter(action=action))

    # --- who gets in ------------------------------------------------------

    def test_staff_status_alone_does_not_open_it(self):
        staff = get_user_model().objects.create_user(
            email="desk@example.com", password="pw", full_name="Desk", is_staff=True
        )
        client = Client(SERVER_NAME="localhost")
        client.force_login(staff)
        response = client.get(reverse("admin:index"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("admin:login"), response["Location"])

    def test_the_index_links_health_and_logs(self):
        response = self.client.get(reverse("admin:index"))
        self.assertContains(response, reverse("admin:system-health"))
        self.assertContains(response, reverse("admin:system-logs"))

    # --- changes ----------------------------------------------------------

    def test_a_change_needs_a_reason(self):
        response = self.client.post(self.url, self.form(unit="bags"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "This field is required")
        self.item.refresh_from_db()
        self.assertEqual(self.item.unit, "kg")
        self.assertEqual(self.entries("admin.change"), [])

    def test_a_change_is_recorded_with_old_and_new_values(self):
        response = self.client.post(self.url, self.form(unit="bags", audit_reason="Supplier delivers in bags"))
        self.assertEqual(response.status_code, 302)
        [entry] = self.entries("admin.change")
        self.assertEqual(entry.changes["fields"]["unit"], ["kg", "bags"])
        self.assertEqual(entry.changes["reason"], "Supplier delivers in bags")
        self.assertEqual(entry.event, self.event)
        self.assertEqual(entry.actor, self.admin)
        self.assertIn("System administrator", entry.summary)
        self.assertIn("Supplier delivers in bags", entry.summary)

    def test_an_addition_is_recorded(self):
        response = self.client.post(reverse("admin:logistics_storeitem_add"), self.form(name="Beans"))
        self.assertEqual(response.status_code, 302)
        [entry] = self.entries("admin.add")
        self.assertEqual(entry.changes["values"]["name"], "Beans")

    # --- deletes ----------------------------------------------------------

    def test_a_delete_needs_a_reason(self):
        url = reverse("admin:logistics_storeitem_delete", args=[self.item.pk])
        response = self.client.post(url, {"post": "yes"})
        self.assertEqual(response.status_code, 302)
        from logistics.models import StoreItem

        self.assertTrue(StoreItem.objects.filter(pk=self.item.pk).exists())

    def test_a_delete_keeps_everything_the_record_held(self):
        url = reverse("admin:logistics_storeitem_delete", args=[self.item.pk])
        self.client.post(url, {"post": "yes", "audit_reason": "Entered twice"})
        from logistics.models import StoreItem

        self.assertFalse(StoreItem.objects.filter(pk=self.item.pk).exists())
        [entry] = self.entries("admin.delete")
        self.assertEqual(entry.changes["values"]["name"], "Rice")
        self.assertEqual(entry.changes["reason"], "Entered twice")
        self.assertEqual(entry.event, self.event)

    def test_a_bulk_delete_needs_a_reason(self):
        from logistics.models import StoreItem

        url = reverse("admin:logistics_storeitem_changelist")
        selection = {"action": "delete_selected", "_selected_action": [self.item.pk], "post": "yes"}
        self.client.post(url, selection)
        self.assertTrue(StoreItem.objects.filter(pk=self.item.pk).exists())

        self.client.post(url, {**selection, "audit_reason": "Test data"})
        self.assertFalse(StoreItem.objects.filter(pk=self.item.pk).exists())
        self.assertEqual(len(self.entries("admin.delete")), 1)

    def test_the_audit_log_itself_cannot_be_changed(self):
        from audit.record import record

        entry = record("events.update", "Something")
        response = self.client.post(
            reverse("admin:audit_auditlog_change", args=[entry.pk]),
            {"summary": "Something else", "audit_reason": "tidying"},
        )
        self.assertEqual(response.status_code, 403)

    def test_the_chain_still_verifies_after_console_work(self):
        from audit.chain import verify

        self.client.post(self.url, self.form(unit="bags", audit_reason="Bags"))
        self.client.post(reverse("admin:logistics_storeitem_delete", args=[self.item.pk]),
                         {"post": "yes", "audit_reason": "Duplicate"})
        self.assertTrue(verify().ok, verify().sentence())

    # --- actions ----------------------------------------------------------

    def test_a_bulk_action_is_recorded(self):
        from accounts.models import AccessToken

        token, _plain = AccessToken.objects.issue(self.admin)
        self.client.post(
            reverse("admin:accounts_accesstoken_changelist"),
            {"action": "revoke_selected", "_selected_action": [token.pk]},
        )
        [entry] = self.entries("admin.action")
        self.assertEqual(entry.changes["action"], "revoke_selected")
        self.assertEqual(entry.changes["count"], 1)

    def test_every_page_of_every_table_still_opens(self):
        """The reason box is added to every form; none may break for it."""
        from django.contrib import admin

        failures = []
        for model, model_admin in admin.site._registry.items():
            opts = model._meta
            name = f"admin:{opts.app_label}_{opts.model_name}"
            pages = [reverse(f"{name}_changelist")]
            if model_admin.has_add_permission(_request(self.admin)):
                pages.append(reverse(f"{name}_add"))
            first = model._default_manager.first()
            if first is not None:
                pages.append(reverse(f"{name}_change", args=[first.pk]))
                pages.append(reverse(f"{name}_delete", args=[first.pk]))
            for page in pages:
                status = self.client.get(page).status_code
                # 403: a table that is read-only by design, e.g. the audit log.
                if status not in (200, 403):
                    failures.append(f"{page} -> {status}")
        self.assertEqual(failures, [])

    # --- health and logs --------------------------------------------------

    def test_the_health_page_reports_the_chain(self):
        response = self.client.get(reverse("admin:system-health"))
        self.assertContains(response, "Audit log chain")
        self.assertContains(response, "Migrations")

    def test_the_health_page_shows_a_broken_chain(self):
        from audit.models import AuditLog
        from audit.record import record

        record("events.update", "One")
        record("events.update", "Two")
        AuditLog.objects.filter(seq=1).update(summary="Changed")
        response = self.client.get(reverse("admin:system-health"))
        self.assertContains(response, "Broken at entry #1")

    def test_the_logs_page_reads_the_log(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder) / "django.log"
            log.write_text(
                "2026-12-22 10:00:00,001 INFO django started\n"
                "2026-12-22 10:00:01,002 ERROR django.request Internal Server Error: /x\n"
                "Traceback (most recent call last):\n"
                '  File "views.py", line 1\n',
                encoding="utf-8",
            )
            with self.settings(LOG_FILE=str(log)):
                response = self.client.get(reverse("admin:system-logs"), {"level": "ERROR"})
        self.assertContains(response, "Internal Server Error")
        self.assertContains(response, "Traceback")
        self.assertNotContains(response, "django started")
