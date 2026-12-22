from django.contrib.admin.apps import AdminConfig


class SystemAdminConfig(AdminConfig):
    """Django's admin, served by the system console site (config/admin_site.py)."""

    default_site = "config.admin_site.SystemAdminSite"
