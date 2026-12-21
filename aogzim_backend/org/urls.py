from django.urls import path

from . import views

app_name = "org"

urlpatterns = [
    path("regions/", views.RegionList.as_view(), name="region-list"),
    path("ministries/", views.MinistryList.as_view(), name="ministry-list"),
    path("ministries/<int:pk>/", views.MinistryDetail.as_view(), name="ministry-detail"),
]
