"""
Payment endpoints that are not scoped under one event.

The per-event ones — the organiser's list and recording cash — live in
`events/urls.py` beside the event they belong to.
"""

from django.urls import path

from . import views

app_name = "payments"

urlpatterns = [
    path("initiate/", views.InitiatePayment.as_view(), name="initiate"),
    path("status/", views.PaymentStatus.as_view(), name="status"),
    path("webhook/paynow/", views.PaynowWebhook.as_view(), name="paynow-webhook"),
    path("<str:reference>/", views.PaymentDetail.as_view(), name="detail"),
    path("<str:reference>/refresh/", views.RefreshPayment.as_view(), name="refresh"),
    path("<str:reference>/refund/", views.RefundPayment.as_view(), name="refund"),
    path("<str:reference>/reject/", views.RejectPayment.as_view(), name="reject"),
]
