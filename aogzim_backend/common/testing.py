from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from rest_framework.test import APIClient


@override_settings(
    # The default hasher is deliberately slow, which is right in production and
    # wrong here: this suite creates users and checks 2FA codes constantly, and
    # the hashing was most of the runtime.
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
)
class ApiTestCase(TestCase):
    """
    Base for tests that call the public API.

    Throttle counters live in the cache, keyed by IP — and every test calls
    from 127.0.0.1. Without clearing it between tests the twenty-first request
    of the whole run gets a 429, which shows up as a wave of unrelated
    failures. Tests that are *about* throttling clear it themselves and then
    deliberately fill it.

    The RBAC grant cache lives there too, so clearing it also stops a role
    granted in one test from being visible in the next.
    """

    def setUp(self):
        super().setUp()
        cache.clear()
        self.client = APIClient()


@override_settings(
    # The production static storage refuses to serve a file that is not in the
    # manifest, and the manifest only exists after collectstatic. Rendering any
    # admin page in a test would otherwise die on admin/css/base.css.
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
)
class AdminTestCase(ApiTestCase):
    """Signed in as a superuser, with the admin's static files serving."""

    def setUp(self):
        super().setUp()
        self.admin = get_user_model().objects.create_superuser(
            email="staff@example.com", password="pw", full_name="Staff Member"
        )
        # SERVER_NAME matches ALLOWED_HOSTS; the default "testserver" is only
        # added automatically by the test runner for the plain Django client.
        self.client = Client(SERVER_NAME="localhost")
        self.client.force_login(self.admin)
