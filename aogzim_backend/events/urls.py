from django.urls import path

from . import views

app_name = "events"

urlpatterns = [
    path("", views.EventList.as_view(), name="event-list"),
    path("status/", views.RegistrationStatus.as_view(), name="registration-status"),
    path("<slug:slug>/", views.EventDetail.as_view(), name="event-detail"),
    path("<slug:slug>/register/", views.RegistrationCreate.as_view(), name="event-register"),
]
