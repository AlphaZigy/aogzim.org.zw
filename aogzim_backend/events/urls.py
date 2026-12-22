"""
Event endpoints.

The public ones sit under `public/` so that a route added to the organiser
side later cannot accidentally become world-readable by sharing a prefix. It
also makes the split obvious in a log.
"""

from django.urls import include, path

from payments import views as payment_views
from programme import views as programme_views
from registrations import views as registration_views

from . import views

app_name = "events"

urlpatterns = [
    # --- public, unauthenticated -------------------------------------------
    path("public/", views.PublicEventList.as_view(), name="public-list"),
    path("public/<slug:slug>/", views.PublicEventDetail.as_view(), name="public-detail"),
    path(
        "public/<slug:slug>/register/",
        registration_views.PublicRegister.as_view(),
        name="public-register",
    ),
    # --- organiser ----------------------------------------------------------
    path("overview/", views.Overview.as_view(), name="overview"),
    path("work/", views.MyWork.as_view(), name="my-work"),
    path("<int:event_id>/work/", views.EventWork.as_view(), name="event-work"),
    path("<int:event_id>/books/", views.Books.as_view(), name="books"),
    path("<int:event_id>/books/<str:action>/", views.BooksAction.as_view(), name="books-action"),
    path("<int:event_id>/review/", views.EventReview.as_view(), name="review"),
    path("<int:event_id>/closeout/", views.Closeout.as_view(), name="closeout"),
    path("", views.EventList.as_view(), name="list"),
    path("<int:event_id>/", views.EventDetail.as_view(), name="detail"),
    path("<int:event_id>/state/", views.EventState.as_view(), name="state"),
    path("<int:event_id>/permissions/", views.MyPermissions.as_view(), name="permissions"),
    path("<int:event_id>/audit/", views.EventAuditLog.as_view(), name="audit"),
    path("<int:event_id>/statistics/", views.EventStatistics.as_view(), name="statistics"),
    path("<int:event_id>/organisers/", views.EventOrganisers.as_view(), name="organisers"),
    path("<int:event_id>/team-roles/", views.TeamRoles.as_view(), name="team-roles"),
    # The gate, attendance and badges live in their own app.
    path("<int:event_id>/", include("checkin.urls")),
    # The event's books: collections, donations, budget and payouts.
    path("<int:event_id>/", include("finance.urls")),
    # Storeroom, equipment and meals; programme, tasks and minutes.
    path("<int:event_id>/", include("logistics.urls")),
    path("<int:event_id>/", include("programme.urls")),
    path(
        "public/<slug:slug>/programme/",
        programme_views.PublicProgramme.as_view(),
        name="public-programme",
    ),
    path(
        "<int:event_id>/registrations/",
        registration_views.EventRegistrations.as_view(),
        name="registration-list",
    ),
    path(
        "<int:event_id>/registrations/export/",
        registration_views.RegistrationsExport.as_view(),
        name="registration-export",
    ),
    path(
        "<int:event_id>/payments/",
        payment_views.EventPayments.as_view(),
        name="payment-list",
    ),
    path(
        "<int:event_id>/payments/verify/",
        payment_views.VerifyPayments.as_view(),
        name="payment-verify",
    ),
    path(
        "<int:event_id>/payments/export/",
        payment_views.PaymentsExport.as_view(),
        name="payment-export",
    ),
    path(
        "<int:event_id>/payments/report/",
        payment_views.TreasurerReport.as_view(),
        name="treasurer-report",
    ),
    path(
        "<int:event_id>/ecocash-numbers/",
        payment_views.ReceivingNumbers.as_view(),
        name="ecocash-numbers",
    ),
    path("<int:event_id>/categories/", views.CategoryList.as_view(), name="category-list"),
    path(
        "<int:event_id>/categories/<int:pk>/",
        views.CategoryDetail.as_view(),
        name="category-detail",
    ),
    path("<int:event_id>/pricing/", views.PricingPeriodList.as_view(), name="pricing-list"),
    path(
        "<int:event_id>/pricing/<int:pk>/",
        views.PricingPeriodDetail.as_view(),
        name="pricing-detail",
    ),
    path("<int:event_id>/prices/", views.PriceGrid.as_view(), name="price-grid"),
    path("<int:event_id>/fields/", views.CustomFieldList.as_view(), name="field-list"),
    path(
        "<int:event_id>/fields/<int:pk>/",
        views.CustomFieldDetail.as_view(),
        name="field-detail",
    ),
]
