"""Mounted under events/<event_id>/ by events.urls, inside its namespace."""

from django.urls import path

from . import views

urlpatterns = [
    path("programme/meta/", views.Meta.as_view(), name="programme-meta"),
    path("programme/sessions/", views.Sessions.as_view(), name="sessions"),
    path("programme/sessions/<int:pk>/", views.SessionDetail.as_view(), name="session"),
    path("programme/publish/", views.Publish.as_view(), name="programme-publish"),
    path("programme/tasks/", views.Tasks.as_view(), name="tasks"),
    path("programme/tasks/<int:pk>/", views.TaskDetail.as_view(), name="task"),
    path("programme/tasks/<int:pk>/done/", views.TaskDone.as_view(), name="task-done"),
    path("programme/timeline/", views.Timeline.as_view(), name="timeline"),
    path("programme/plan/apply/", views.ApplyTemplate.as_view(), name="plan-apply"),
    path("programme/plan/save/", views.SaveTemplate.as_view(), name="plan-save"),
    path("programme/meetings/", views.Meetings.as_view(), name="meetings"),
    path("programme/meetings/<int:pk>/", views.MeetingDetail.as_view(), name="meeting"),
]
