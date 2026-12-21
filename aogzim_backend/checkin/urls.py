"""Mounted under /events/<event_id>/ — see events/urls.py."""

from django.urls import path

from . import views

urlpatterns = [
    path("check-in/roster/", views.Roster.as_view(), name="checkin-roster"),
    path("check-in/", views.Scans.as_view(), name="checkin-scans"),
    path("check-in/<int:pk>/undo/", views.Undo.as_view(), name="checkin-undo"),
    path("attendance/", views.Attendance.as_view(), name="attendance"),
    path("badges/", views.Badges.as_view(), name="badges"),
]
