"""
Two-step sign-in.

    POST /auth/login/         email + password      -> a challenge id
    POST /auth/resend-code/   challenge             -> a fresh code
    POST /auth/verify-2fa/    challenge + code      -> a bearer token
    GET  /auth/me/            token                 -> the user and permissions
    POST /auth/logout/        token                 -> revokes it

Two habits run through the whole module.

**One message for every way a sign-in can fail.** Wrong password, unknown
address, disabled account and expired challenge all answer the same thing.
Distinguishing them turns the login form into a tool for discovering which
church addresses have accounts. The single exception is a spent resend chain,
which is only reachable with a valid challenge id and so describes nothing but
itself.

**The password is never re-sent.** Step two carries the opaque challenge id and
the emailed code, so a shoulder-surfed second step is worth one expiring code
rather than a password.
"""

import logging

from django.conf import settings
from django.contrib.auth import authenticate
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from audit.record import client_ip, record

from .access import forget
from .api import IsAuthenticated
from .emails import send_code
from .models import AccessToken, LoginChallenge, TrustedDevice
from .serializers import LoginSerializer, UserSerializer, VerifySerializer

logger = logging.getLogger(__name__)

# Deliberately identical for every failure mode in step one.
SIGN_IN_FAILED = "That email address and password do not match an account."
CHALLENGE_FAILED = (
    "That code is not right, or it has expired. Start again from your password."
)


def _agent(request):
    return request.META.get("HTTP_USER_AGENT", "")


def _issue(user, request, note, *, trust_device=False):
    """
    Issues a token and returns the signed-in response body.

    `trust_device` mints a second, long-lived token that lets this browser skip
    the emailed code next time. It is only ever passed after a code has
    actually been checked — a device cannot trust itself.
    """
    token, plain = AccessToken.objects.issue(
        user, ip=client_ip(request), user_agent=_agent(request)
    )

    # Django keeps `last_login` up to date through `django.contrib.auth.login`,
    # which this never calls — there is no session. Without setting it here the
    # People screen tells an administrator that somebody who signs in daily has
    # "never signed in", which is worse than showing nothing.
    user.last_login = timezone.now()
    user.save(update_fields=["last_login"])
    record(
        "auth.sign_in",
        f"{user.get_full_name()} signed in ({note}).",
        actor=user,
        request=request,
        target=user,
    )
    body = {
        "token": plain,
        "expires_at": token.expires_at,
        "user": UserSerializer(user).data,
    }

    if trust_device and settings.TRUSTED_DEVICE_DAYS > 0:
        device, device_token = TrustedDevice.objects.trust(
            user, ip=client_ip(request), user_agent=_agent(request)
        )
        body["device"] = device_token
        body["device_expires_at"] = device.expires_at
        record(
            "auth.trust_device",
            f"{user.get_full_name()} trusted {device.label} for "
            f"{settings.TRUSTED_DEVICE_DAYS} days.",
            actor=user,
            request=request,
            target=user,
        )

    return body


class Login(APIView):
    """Step one. Answers with a challenge, never with a token."""

    authentication_classes = []
    permission_classes = []
    throttle_scope = "auth"

    def post(self, request):
        form = LoginSerializer(data=request.data)
        form.is_valid(raise_exception=True)

        user = authenticate(
            request,
            username=form.validated_data["email"],
            password=form.validated_data["password"],
        )

        # `authenticate` already returns None for an inactive user, but saying
        # so explicitly keeps the intent readable if that default ever changes.
        if user is None or not user.is_active:
            logger.info("Failed sign-in for %s", form.validated_data["email"])
            return Response({"detail": SIGN_IN_FAILED}, status=status.HTTP_400_BAD_REQUEST)

        if not self.has_portal_access(user):
            return Response(
                {"detail": "This account has no organiser access. Ask an administrator."},
                status=status.HTTP_403_FORBIDDEN,
            )

        if not user.two_factor_enabled:
            return Response(_issue(user, request, "no second factor required"))

        # A browser that has already passed the second factor and has not
        # changed since is not asked again. The password was still required to
        # get here — this decides whether a *code* is also needed, and section
        # 5's two steps become "every device once" rather than "every morning".
        device = TrustedDevice.objects.resolve(
            form.validated_data.get("device"), user, user_agent=_agent(request)
        )
        if device is not None:
            device.used()
            return Response(_issue(user, request, f"on a trusted device — {device.label}"))

        challenge, code = LoginChallenge.start(
            user, ip=client_ip(request), user_agent=_agent(request)
        )

        try:
            send_code(user, code, request_ip=client_ip(request))
        except Exception:  # noqa: BLE001 - reported to the caller, not raised
            logger.exception("Could not email a 2FA code to %s", user.email)
            challenge.delete()
            return Response(
                {
                    "detail": "We could not send your sign-in code. "
                    "Try again shortly, or contact the administrator."
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        return Response(
            {
                "challenge": challenge.challenge,
                "expires_at": challenge.expires_at,
                "sent_to": self.mask(user.email),
                "resends_left": LoginChallenge.MAX_RESENDS,
                "detail": "Enter the six-digit code we have emailed you.",
            }
        )

    @staticmethod
    def has_portal_access(user):
        """
        Whether this account is for the organiser portal at all.

        Members never have accounts, so anyone here should hold a role: a
        system role of their own, or a role on at least one event's team (most
        ministry organisers hold only the latter). An account with neither
        would sign in successfully and then find every screen empty, which
        reads as a broken system rather than a missing role.
        """
        return (
            user.is_superuser
            or user.user_roles.exists()
            or user.event_assignments.filter(role__isnull=False).exists()
        )

    @staticmethod
    def mask(email):
        """`s******t@aogzim.org.zw` — enough to recognise, not to harvest."""
        name, _, domain = email.partition("@")
        if len(name) <= 2:
            return f"{name[0]}*@{domain}"
        return f"{name[0]}{'*' * (len(name) - 2)}{name[-1]}@{domain}"


class ResendCode(APIView):
    """
    A fresh code for a challenge in progress.

    An expired code is the commonest reason to be here, so expiry is expressly
    not a refusal — see `LoginChallenge.can_resend`. Nothing is given away by
    it: the caller already holds a challenge id, which only the right password
    produces.

    The old challenge is retired rather than re-sent: two live codes for one
    sign-in doubles the guessing surface for no benefit, and the attempt
    counter would reset every time someone pressed the button.
    """

    authentication_classes = []
    permission_classes = []
    throttle_scope = "auth-resend"

    def post(self, request):
        challenge = LoginChallenge.objects.select_related("user").filter(
            challenge=request.data.get("challenge") or ""
        ).first()

        if challenge is None or challenge.consumed_at is not None:
            return Response({"detail": CHALLENGE_FAILED}, status=status.HTTP_400_BAD_REQUEST)

        if not challenge.can_resend:
            # Distinguished from CHALLENGE_FAILED on purpose. The uniform
            # message exists so the login form cannot be used to discover which
            # addresses have accounts; this answer is only ever reached by a
            # caller who already passed the password, and it reveals nothing
            # except that this particular sign-in has run its course. Telling
            # them that plainly is the difference between starting again and
            # pressing a dead button.
            return Response(
                {
                    "detail": "Too many codes for one sign-in. "
                    "Start again from your password.",
                    "code": "chain_exhausted",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        user = challenge.user
        challenge.superseded_at = timezone.now()
        challenge.save(update_fields=["superseded_at"])

        fresh, code = LoginChallenge.start(
            user,
            ip=client_ip(request),
            user_agent=_agent(request),
            previous=challenge,
        )
        try:
            send_code(user, code, request_ip=client_ip(request))
        except Exception:  # noqa: BLE001
            logger.exception("Could not re-send a 2FA code to %s", user.email)
            fresh.delete()
            # Put the old challenge back rather than stranding the sign-in on a
            # chain whose only live link was just deleted.
            challenge.superseded_at = None
            challenge.save(update_fields=["superseded_at"])
            return Response(
                {"detail": "We could not send your sign-in code. Try again shortly."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        return Response(
            {
                "challenge": fresh.challenge,
                "expires_at": fresh.expires_at,
                "sent_to": Login.mask(user.email),
                "resends_left": LoginChallenge.MAX_RESENDS - fresh.resends,
                "detail": "A new code is on its way.",
            }
        )


class Verify(APIView):
    """Step two. The code is checked here and the token issued."""

    authentication_classes = []
    permission_classes = []
    throttle_scope = "auth-verify"

    def post(self, request):
        form = VerifySerializer(data=request.data)
        form.is_valid(raise_exception=True)

        challenge = LoginChallenge.objects.select_related("user").filter(
            challenge=form.validated_data["challenge"]
        ).first()

        if challenge is None or not challenge.verify(form.validated_data["code"]):
            if challenge is not None:
                logger.info(
                    "Failed 2FA for %s (attempt %s)", challenge.user.email, challenge.attempts
                )
            return Response({"detail": CHALLENGE_FAILED}, status=status.HTTP_400_BAD_REQUEST)

        user = challenge.user
        if not user.is_active:
            return Response({"detail": SIGN_IN_FAILED}, status=status.HTTP_400_BAD_REQUEST)

        return Response(
            _issue(
                user,
                request,
                "with a 2FA code",
                trust_device=form.validated_data["remember_device"],
            )
        )


class Me(APIView):
    """Who the token belongs to, and what they may do."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)


class Logout(APIView):
    """Revokes the token used to make this call."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        token = getattr(request, "auth_token", None) or request.auth
        if isinstance(token, AccessToken):
            token.revoke()
        forget(request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class RevokeAll(APIView):
    """
    Signs the user out everywhere.

    The answer to "I think someone has my laptop" that does not require an
    administrator, and the reason tokens are rows rather than self-contained
    JWTs — there is something to revoke.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request):
        now = timezone.now()
        count = AccessToken.objects.filter(
            user=request.user, revoked_at__isnull=True
        ).update(revoked_at=now)

        # And every device's excuse from the second factor. Otherwise "sign
        # out everywhere" leaves the one thing worth revoking in place: a
        # browser that only needs the password to get back in.
        forgotten = TrustedDevice.objects.filter(
            user=request.user, revoked_at__isnull=True
        ).update(revoked_at=now)

        record(
            "auth.revoke_all",
            f"{request.user.get_full_name()} signed out of all devices "
            f"({count} session(s), {forgotten} trusted device(s)).",
            request=request,
            target=request.user,
        )
        return Response({"revoked": count})
