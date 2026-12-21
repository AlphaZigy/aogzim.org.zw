"""
How DRF learns who the caller is, and what they may do.

`TokenAuthentication` reads the bearer token issued after 2FA.
`HasPermission` and `EventPermission` are the enforcement points — section
11.1: "Hiding revenue in React is not security."

Views declare what they need rather than checking inline:

    class RegistrationList(ListAPIView):
        permission_classes = [EventPermission]
        required_permission = "registrations.view"

        def get_event(self):
            return get_object_or_404(Event, slug=self.kwargs["slug"])

Declaring it means the requirement is visible in the class, and a view that
forgets to declare one is refused outright by `HasPermission` rather than
quietly defaulting to open.
"""

from rest_framework import authentication, exceptions, permissions

from .access import has_permission
from .models import AccessToken


class TokenAuthentication(authentication.BaseAuthentication):
    """`Authorization: Bearer <token>`."""

    keyword = "Bearer"

    def authenticate(self, request):
        header = authentication.get_authorization_header(request).split()
        if not header or header[0].lower() != self.keyword.lower().encode():
            return None
        if len(header) != 2:
            raise exceptions.AuthenticationFailed("Malformed Authorization header.")

        try:
            key = header[1].decode()
        except UnicodeError as error:
            raise exceptions.AuthenticationFailed("Malformed token.") from error

        token = AccessToken.objects.resolve(key)
        if token is None:
            # One message for expired, revoked and invented tokens alike:
            # distinguishing them tells an attacker which guesses were close.
            raise exceptions.AuthenticationFailed("Sign in again.")
        if not token.user.is_active:
            raise exceptions.AuthenticationFailed("This account is disabled.")

        token.touch()
        request.auth_token = token
        return (token.user, token)

    def authenticate_header(self, request):
        return self.keyword


class IsAuthenticated(permissions.BasePermission):
    message = "Sign in to continue."

    def has_permission(self, request, view):
        user = getattr(request, "user", None)
        return bool(user and user.is_authenticated and user.is_active)


class HasPermission(IsAuthenticated):
    """
    Checks `view.required_permission`, unscoped.

    For resources that are not about one event — the user list, the role
    editor. An event-scoped permission checked through this class answers
    "could they do it to some event", which is right for showing a section and
    wrong for acting on one; use `EventPermission` to act.
    """

    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False

        code = getattr(view, "required_permission", None)
        if not code:
            # Not an oversight to paper over. A view behind this class that
            # names no permission is a bug, and failing closed makes it one
            # that is found in development rather than in production.
            raise exceptions.PermissionDenied(
                "This endpoint declares no required_permission."
            )

        if not has_permission(request.user, code):
            raise exceptions.PermissionDenied(self.denial(code))
        return True

    @staticmethod
    def denial(code):
        return f"Your role does not include {code}."


class EventPermission(HasPermission):
    """
    Checks the permission against the event the view is working on.

    The view supplies the event through `get_event()`. Making the view name
    the event, rather than each handler remembering to pass one, is what stops
    "Access = Role Permission AND Event Assignment" from being enforced on
    some endpoints and forgotten on others.
    """

    def has_permission(self, request, view):
        if not IsAuthenticated().has_permission(request, view):
            return False

        code = getattr(view, "required_permission", None)
        if not code:
            raise exceptions.PermissionDenied(
                "This endpoint declares no required_permission."
            )

        event = view.get_event() if hasattr(view, "get_event") else None
        if not has_permission(request.user, code, event=event):
            if event is not None and has_permission(request.user, code):
                raise exceptions.PermissionDenied(
                    "You are not assigned to this event."
                )
            raise exceptions.PermissionDenied(self.denial(code))

        request.event = event
        return True


def method_permissions(**by_method):
    """
    Builds a permission class whose requirement depends on the HTTP method.

    Reading and writing the same resource are different capabilities —
    `registrations.view` to GET a list, `registrations.create` to POST to it —
    and one class per pair would be a lot of near-identical classes.

        permission_classes = [method_permissions(
            GET="registrations.view", POST="registrations.create")]
    """

    class MethodPermission(EventPermission):
        def has_permission(self, request, view):
            code = by_method.get(request.method)
            if code is None:
                raise exceptions.PermissionDenied(
                    f"{request.method} is not permitted here."
                )
            view.required_permission = code
            return super().has_permission(request, view)

    return MethodPermission
