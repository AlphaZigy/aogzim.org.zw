from django.urls import path

from . import views

app_name = "directory"

urlpatterns = [
    path("", views.Entries.as_view(), name="entries"),
    path("<int:pk>/", views.EntryDetail.as_view(), name="entry"),
]
