from django.urls import path

from . import admin_api, invitations, views

app_name = "accounts"

urlpatterns = [
    path("login/", views.Login.as_view(), name="login"),
    path("resend-code/", views.ResendCode.as_view(), name="resend-code"),
    path("verify-2fa/", views.Verify.as_view(), name="verify-2fa"),
    path("me/", views.Me.as_view(), name="me"),
    path("logout/", views.Logout.as_view(), name="logout"),
    path("logout-everywhere/", views.RevokeAll.as_view(), name="logout-everywhere"),
    # Managing people, from inside the portal rather than the Django admin.
    path("people/", admin_api.PeopleList.as_view(), name="people"),
    path("people/<int:pk>/", admin_api.PersonDetail.as_view(), name="person"),
    path("people/<int:pk>/access/", admin_api.PersonAccess.as_view(), name="person-access"),
    path("people/<int:pk>/roles/", admin_api.ManageRoles.as_view(), name="person-roles"),
    path("roles/", admin_api.RoleList.as_view(), name="roles"),
    path("invitations/", invitations.InvitationList.as_view(), name="invitations"),
    path(
        "invitations/<int:pk>/",
        invitations.InvitationDetail.as_view(),
        name="invitation",
    ),
    path(
        "join/<str:token>/",
        invitations.AcceptInvitation.as_view(),
        name="accept-invitation",
    ),
]
