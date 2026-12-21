"""Mounted under events/<event_id>/ by events.urls, inside its namespace."""

from django.urls import path

from . import views

urlpatterns = [
    path("logistics/meta/", views.Meta.as_view(), name="logistics-meta"),
    path("logistics/store/", views.Store.as_view(), name="store"),
    path("logistics/store/<int:pk>/", views.StoreItemDetail.as_view(), name="store-item"),
    path("logistics/store/<int:pk>/movements/", views.Movements.as_view(), name="store-movements"),
    path("logistics/movements/<int:pk>/void/", views.MovementVoid.as_view(), name="movement-void"),
    path("logistics/donated-goods/", views.DonatedGoods.as_view(), name="donated-goods"),
    path(
        "logistics/donated-goods/<int:pk>/receive/",
        views.ReceiveDonation.as_view(),
        name="receive-donation",
    ),
    path("logistics/equipment/", views.EquipmentList.as_view(), name="equipment"),
    path("logistics/equipment/<int:pk>/", views.EquipmentDetail.as_view(), name="equipment-item"),
    path("logistics/meals/", views.Meals.as_view(), name="meals"),
    path("logistics/meals/<int:pk>/", views.MealDetail.as_view(), name="meal"),
]
