from django.urls import path

from . import views

app_name = "hymnal"

urlpatterns = [
    path("testers/", views.TesterSignupCreate.as_view(), name="tester-signup"),
    path("hymns/", views.HymnList.as_view(), name="hymn-list"),
    path("hymns/<slug:collection>/<str:number>/", views.HymnDetail.as_view(), name="hymn-detail"),
    path("corrections/", views.CorrectionCreate.as_view(), name="correction-create"),
]
