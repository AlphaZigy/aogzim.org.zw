from django.urls import path

from . import views

app_name = "org"

urlpatterns = [
    path("regions/", views.RegionList.as_view(), name="region-list"),
]
