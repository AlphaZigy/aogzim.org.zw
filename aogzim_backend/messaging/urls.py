from django.urls import path

from . import views

app_name = "messaging"

urlpatterns = [
    path("whatsapp/inbound/", views.WhatsAppWebhook.as_view(), name="whatsapp-inbound"),
    path("whatsapp/status/", views.WhatsAppStatusWebhook.as_view(), name="whatsapp-status"),
]
