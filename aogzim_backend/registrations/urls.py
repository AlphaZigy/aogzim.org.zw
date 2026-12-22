"""
Registration endpoints that are not scoped under one event's URL.

The per-event ones live in `events/urls.py` beside the event they belong to,
so that a single file shows everything an event exposes.
"""

from django.urls import path

from . import views

app_name = "registrations"

urlpatterns = [
    path("status/", views.StatusLookup.as_view(), name="status"),
    path("<str:reference>/cancel/", views.RegistrationCancel.as_view(), name="cancel"),
    path(
        "<str:reference>/corrections/",
        views.RegistrationCorrections.as_view(),
        name="corrections",
    ),
]
