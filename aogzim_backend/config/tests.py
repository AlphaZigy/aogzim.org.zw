"""
The admin has to stay reachable, including on a half-finished deploy.

Every page of it renders a template, and every one of those templates asks for
a stylesheet through `{% static %}`. That single dependency has already taken
the whole admin down once in production while the JSON API carried on
answering, which is a hard fault to read from the outside: the place you would
go to diagnose it is the place that is broken.
"""

import tempfile

from django.contrib import admin
from django.conf import settings
from django.contrib.staticfiles.storage import staticfiles_storage
from django.test import TestCase, override_settings

from accounts.models import User


class AdminReachableTests(TestCase):
    """Every registered model's changelist, under production settings."""

    @classmethod
    def setUpTestData(cls):
        cls.admin_user = User.objects.create_superuser(
            email="deploy-check@aogzim.org.zw", password="x9-not-a-real-password"
        )

    def changelists(self):
        for model in admin.site._registry:
            meta = model._meta
            yield f"/{settings.URL_PREFIX}admin/{meta.app_label}/{meta.model_name}/"

    @override_settings(DEBUG=False, SECURE_SSL_REDIRECT=False, ALLOWED_HOSTS=["testserver"])
    def test_every_changelist_renders_without_a_collected_manifest(self):
        """
        The regression: `collectstatic` has not run on this deploy.

        Manifest storage answers a name it cannot find with `ValueError`, which
        reaches the browser as 500 on every admin page. Pointing STATIC_ROOT at
        an empty directory is exactly that situation.
        """
        self.client.force_login(self.admin_user)
        with tempfile.TemporaryDirectory() as empty:
            with override_settings(STATIC_ROOT=empty):
                for url in self.changelists():
                    with self.subTest(url=url):
                        self.assertEqual(self.client.get(url).status_code, 200)

    @override_settings(DEBUG=False, SECURE_SSL_REDIRECT=False, ALLOWED_HOSTS=["testserver"])
    def test_every_changelist_renders_normally(self):
        self.client.force_login(self.admin_user)
        for url in self.changelists():
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)


class StaticStorageTests(TestCase):
    @override_settings(DEBUG=False)
    def test_a_collected_file_keeps_its_hashed_url(self):
        """The point of the manifest — cache-busting — must still work."""
        url = staticfiles_storage.url("admin/css/base.css")
        self.assertRegex(url, r"/admin/css/base\.[0-9a-f]{12}\.css$")

    @override_settings(DEBUG=False)
    def test_an_unknown_file_falls_back_instead_of_raising(self):
        url = staticfiles_storage.url("admin/css/not-a-real-file.css")
        self.assertTrue(url.endswith("/admin/css/not-a-real-file.css"))
