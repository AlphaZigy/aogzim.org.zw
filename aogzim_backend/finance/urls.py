"""Mounted under events/<event_id>/ by events.urls, inside its namespace."""

from django.urls import path

from . import views

urlpatterns = [
    path("finance/meta/", views.Meta.as_view(), name="finance-meta"),
    path("finance/summary/", views.Summary.as_view(), name="finance-summary"),
    path("finance/targets/", views.Targets.as_view(), name="finance-targets"),
    path("finance/collections/", views.Collections.as_view(), name="finance-collections"),
    path(
        "finance/collections/<int:pk>/verify/",
        views.CollectionAction.as_view(),
        {"action": "verify"},
        name="finance-collection-verify",
    ),
    path(
        "finance/collections/<int:pk>/void/",
        views.CollectionAction.as_view(),
        {"action": "void"},
        name="finance-collection-void",
    ),
    path("finance/donations/", views.Donations.as_view(), name="finance-donations"),
    path(
        "finance/donations/<int:pk>/void/",
        views.DonationVoid.as_view(),
        name="finance-donation-void",
    ),
    path("finance/budget/", views.Budget.as_view(), name="finance-budget"),
    path("finance/budget/<int:pk>/", views.BudgetLineDetail.as_view(), name="finance-line"),
    path(
        "finance/budget/<int:pk>/decide/", views.BudgetDecide.as_view(), name="finance-line-decide"
    ),
    path("finance/budget/<int:pk>/void/", views.BudgetVoid.as_view(), name="finance-line-void"),
    path(
        "finance/budget/<int:pk>/payouts/", views.Payouts.as_view(), name="finance-payouts"
    ),
    path(
        "finance/payouts/<int:pk>/void/", views.PayoutVoid.as_view(), name="finance-payout-void"
    ),
]
