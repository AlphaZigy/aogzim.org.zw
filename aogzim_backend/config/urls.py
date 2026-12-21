"""
Root URL configuration.

`URL_PREFIX` decides where these sit under the host. On the api.aogzim.org.zw
subdomain the app is the whole site, so the prefix is empty and the endpoints
are `/hymnal/…`. In development it defaults to `api/`, which is the path the
Vite dev server proxies — so the website calls the same relative URL either way.
"""

from django.conf import settings
from django.contrib import admin
from django.urls import include, path
from django.views.static import serve

PREFIX = settings.URL_PREFIX

urlpatterns = [
    path(f"{PREFIX}admin/", admin.site.urls),
    path(f"{PREFIX}hymnal/", include("hymnal.urls")),
    # Mashava Ultra-REG. Sign-in and event management; the registration and
    # payment endpoints join them as their phases land.
    path(f"{PREFIX}auth/", include("accounts.urls")),
    path(f"{PREFIX}events/", include("events.urls")),
    path(f"{PREFIX}registrations/", include("registrations.urls")),
    path(f"{PREFIX}payments/", include("payments.urls")),
    path(f"{PREFIX}org/", include("org.urls")),
    path(f"{PREFIX}", include("messaging.urls")),
]

# Uploaded files — event banners, and nothing else at present.
#
# Django serves these itself rather than leaving it to Apache. On a dedicated
# subdomain the Python app answers every request, so there is no document root
# for Apache to serve them from; and the volume here is a handful of images on
# a low-traffic site, which is squarely within what this can carry. WhiteNoise
# handles the static files, which are the ones under real load.
urlpatterns += [
    path(
        f"{PREFIX}media/<path:path>",
        serve,
        {"document_root": settings.MEDIA_ROOT},
        name="media",
    ),
]

admin.site.site_header = "AOG Zimbabwe"
admin.site.site_title = "AOG Zimbabwe"
admin.site.index_title = "Website administration"
