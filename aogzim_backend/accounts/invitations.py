"""
Inviting staff to the portal, and accepting an invitation.

Staff accounts only — administrators, the national events team, treasurers
and ministry organisers. Members never have an account and are never invited.

Sending is `users.create`. What the new person may do is decided at the moment
of inviting and checked against the inviter's own rights then, with the same
rules as everywhere else:

* a system role needs `roles.manage`, and one covering every event needs a
  superuser — as on People;
* an event role must be one the inviter could give on that event themselves
  (`access.cannot_grant`) — as on an event's Team tab;
* a region-limited role (Ministry Organiser) needs a region.

Nothing is granted until the person accepts, chooses a password and so proves
they hold the mailbox.
"""

import logging

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from audit.record import record

from .access import cannot_grant, forget, grants
from .api import method_permissions
from .emails import invitation_email
from .models import Invitation, Role, User, UserRole

logger = logging.getLogger(__name__)


def invitation_link(raw_token):
    return f"{settings.PORTAL_URL}/join/{raw_token}"


def deliver(invitation, raw_token):
    """
    Sends the invitation email and records the outcome on the row.

    A failure is stored rather than raised: the invitation exists either way,
    and the list shows "not sent — resend" instead of the inviter being told
    the whole thing failed when only the mail server did.
    """
    try:
        sent = invitation_email(invitation, invitation_link(raw_token)).send(fail_silently=False)
    except Exception as error:  # noqa: BLE001 - recorded on the row, shown in the list
        logger.exception("Could not send invitation %s", invitation.pk)
        invitation.sent_at = None
        invitation.send_error = str(error)[:300] or error.__class__.__name__
    else:
        invitation.sent_at = timezone.now() if sent else None
        invitation.send_error = "" if sent else "The mail server did not accept the message."
    invitation.save(update_fields=["sent_at", "send_error"])
    return invitation.sent_at is not None


# ------------------------------------------------------------- serializers --


class InvitationSerializer(serializers.ModelSerializer):
    state = serializers.CharField(read_only=True)
    region_name = serializers.CharField(source="region.name", read_only=True, default="")
    ministry_name = serializers.CharField(source="ministry.name", read_only=True, default="")
    event_name = serializers.CharField(source="event.name", read_only=True, default="")
    event_role_name = serializers.CharField(source="event_role.name", read_only=True, default="")
    system_role_names = serializers.SerializerMethodField()
    invited_by_name = serializers.CharField(
        source="invited_by.full_name", read_only=True, default=""
    )

    class Meta:
        model = Invitation
        fields = [
            "id",
            "email",
            "full_name",
            "phone",
            "region",
            "region_name",
            "ministry",
            "ministry_name",
            "event",
            "event_name",
            "event_role",
            "event_role_name",
            "system_role_names",
            "state",
            "sent_at",
            "send_error",
            "expires_at",
            "created_at",
            "accepted_at",
            "invited_by_name",
        ]

    def get_system_role_names(self, invitation):
        return [role.name for role in invitation.system_roles.all()]


class NewInvitationSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    full_name = serializers.CharField(max_length=150)
    phone = serializers.CharField(max_length=40, required=False, allow_blank=True, default="")
    region = serializers.PrimaryKeyRelatedField(
        queryset=Invitation._meta.get_field("region").related_model.objects.filter(
            is_active=True
        ),
        required=False,
        allow_null=True,
    )
    ministry = serializers.PrimaryKeyRelatedField(
        queryset=Invitation._meta.get_field("ministry").related_model.objects.filter(
            is_active=True
        ),
        required=False,
        allow_null=True,
    )
    system_roles = serializers.ListField(
        child=serializers.SlugField(), required=False, default=list
    )
    event = serializers.PrimaryKeyRelatedField(
        queryset=Invitation._meta.get_field("event").related_model.objects.filter(
            is_active=True
        ),
        required=False,
        allow_null=True,
    )
    event_role = serializers.SlugField(required=False, allow_blank=True, default="")

    def validate_email(self, value):
        email = value.strip().lower()
        if User.objects.filter(email=email).exists():
            raise serializers.ValidationError(
                "Somebody already has an account with that address. Add them to the "
                "event's team instead."
            )
        if any(i.is_open for i in Invitation.objects.filter(email=email)):
            raise serializers.ValidationError(
                "There is already an open invitation for that address. Resend it "
                "rather than sending a second."
            )
        return email

    def validate_full_name(self, value):
        return " ".join(value.split())


# -------------------------------------------------------------------- views --


class _Unscoped:
    """Invitations are about people, not one event: the class asks, gets None."""

    def get_event(self):
        return None


class InvitationList(_Unscoped, APIView):
    permission_classes = [method_permissions(GET="users.view", POST="users.create")]

    def get(self, request):
        invitations = Invitation.objects.select_related(
            "region", "ministry", "event", "event_role", "invited_by"
        ).prefetch_related("system_roles")
        state = request.query_params.get("state")
        if state == "pending":
            invitations = invitations.filter(
                accepted_at__isnull=True,
                revoked_at__isnull=True,
                expires_at__gt=timezone.now(),
            )
        return Response(InvitationSerializer(invitations[:200], many=True).data)

    def post(self, request):
        form = NewInvitationSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        data = form.validated_data

        system_roles, event_role, problem = self.check_grants(request.user, data)
        if problem:
            return Response({"detail": problem}, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            invitation = Invitation(
                email=data["email"],
                full_name=data["full_name"],
                phone=data["phone"],
                region=data.get("region"),
                ministry=data.get("ministry"),
                event=data.get("event") if event_role else None,
                event_role=event_role,
                invited_by=request.user,
            )
            raw = Invitation.objects.issue(invitation)
            invitation.save()
            invitation.system_roles.set(system_roles)

        sent = deliver(invitation, raw)

        what = ", ".join(
            [r.name for r in system_roles]
            + ([f"{event_role.name} on {invitation.event.name}"] if event_role else [])
        )
        record(
            "users.create",
            f"{request.user.get_full_name()} invited {invitation.full_name} "
            f"({invitation.email}) as {what}.",
            request=request,
            event=invitation.event,
            target=invitation,
        )
        return Response(
            {**InvitationSerializer(invitation).data, "sent": sent},
            status=status.HTTP_201_CREATED,
        )

    @staticmethod
    def check_grants(inviter, data):
        """`(system_roles, event_role, problem)` — the roles to give, or why not."""
        slugs = data["system_roles"]
        system_roles = list(Role.objects.filter(slug__in=slugs))
        unknown = set(slugs) - {role.slug for role in system_roles}
        if unknown:
            return [], None, f"No such role: {', '.join(sorted(unknown))}."
        if any(role.kind != Role.SYSTEM for role in system_roles):
            return [], None, "Event roles are given on an event, not as system roles."
        if system_roles and not (
            inviter.is_superuser or "roles.manage" in grants(inviter)[0]
        ):
            return [], None, "Inviting somebody is one permission; granting system roles is another."
        over_reach = [role.name for role in system_roles if role.all_events]
        if over_reach and not inviter.is_superuser:
            return [], None, (
                f"Only a superuser can grant {', '.join(over_reach)} — it covers every "
                "event, without per-event assignment."
            )

        event_role = None
        if data.get("event_role"):
            event = data.get("event")
            if event is None:
                return [], None, "Choose the event the role is for."
            event_role = (
                Role.objects.filter(slug=data["event_role"]).prefetch_related("permissions").first()
            )
            problem = cannot_grant(inviter, event_role, event)
            if problem:
                return [], None, problem
            if event_role.region_scoped and data.get("region") is None:
                return [], None, (
                    f"{event_role.name} works with one region's people. Choose their region."
                )

        if not system_roles and event_role is None:
            # An account with no role signs in to an empty portal, which reads
            # as a broken system rather than a step that was missed.
            return [], None, (
                "Choose what they will do: a role on an event, a system role, or both."
            )
        return system_roles, event_role, None


class InvitationDetail(_Unscoped, APIView):
    """POST resends (with a new link), DELETE withdraws."""

    permission_classes = [method_permissions(POST="users.create", DELETE="users.create")]

    def post(self, request, pk):
        invitation = get_object_or_404(Invitation, pk=pk)
        if invitation.accepted_at or invitation.revoked_at:
            return Response(
                {"detail": f"This invitation was {invitation.state}; it cannot be resent."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        raw = Invitation.objects.issue(invitation)
        invitation.save(update_fields=["token_hash", "expires_at"])
        sent = deliver(invitation, raw)
        record(
            "users.create",
            f"{request.user.get_full_name()} resent {invitation.full_name}'s invitation.",
            request=request,
            event=invitation.event,
            target=invitation,
        )
        return Response({**InvitationSerializer(invitation).data, "sent": sent})

    def delete(self, request, pk):
        invitation = get_object_or_404(Invitation, pk=pk)
        if invitation.is_open:
            invitation.revoked_at = timezone.now()
            invitation.save(update_fields=["revoked_at"])
            record(
                "users.create",
                f"{request.user.get_full_name()} withdrew {invitation.full_name}'s invitation.",
                request=request,
                event=invitation.event,
                target=invitation,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class AcceptInvitation(APIView):
    """
    The page the invitation link opens. Public: the token is the credential.

    GET shows who the invitation is for. POST sets the password and creates
    the account, after which the person signs in the ordinary way — password
    and the emailed code. Accepting does not sign them in: the first sign-in
    is the moment their device is checked, like every other.
    """

    authentication_classes = []
    permission_classes = []
    throttle_scope = "auth"

    GONE = "This invitation link is no longer valid. Ask whoever invited you to send a new one."

    def get(self, request, token):
        invitation = Invitation.objects.resolve(token)
        if invitation is None:
            return Response({"detail": self.GONE}, status=status.HTTP_404_NOT_FOUND)
        return Response(
            {
                "email": invitation.email,
                "full_name": invitation.full_name,
                "phone": invitation.phone,
                "region": invitation.region.name if invitation.region else "",
                "ministry": invitation.ministry.name if invitation.ministry else "",
                "event": invitation.event.name if invitation.event else "",
                "event_role": invitation.event_role.name if invitation.event_role else "",
                "system_roles": [role.name for role in invitation.system_roles.all()],
                "invited_by": (
                    invitation.invited_by.get_full_name() if invitation.invited_by else ""
                ),
                "expires_at": invitation.expires_at,
            }
        )

    def post(self, request, token):
        from events.models import EventUserAssignment

        with transaction.atomic():
            # Locked, so the same link submitted twice at once makes one
            # account, not two attempts that both pass the "is it open" check.
            invitation = Invitation.objects.resolve(token)
            if invitation is not None:
                invitation = Invitation.objects.select_for_update().get(pk=invitation.pk)
            if invitation is None or not invitation.is_open:
                return Response({"detail": self.GONE}, status=status.HTTP_404_NOT_FOUND)

            full_name = " ".join(str(request.data.get("full_name") or invitation.full_name).split())
            phone = str(request.data.get("phone") or invitation.phone or "")
            password = str(request.data.get("password") or "")

            errors = {}
            if not full_name:
                errors["full_name"] = ["Enter your name."]
            candidate = User(email=invitation.email, full_name=full_name)
            try:
                validate_password(password, user=candidate)
            except DjangoValidationError as error:
                errors["password"] = list(error.messages)
            if User.objects.filter(email=invitation.email).exists():
                errors["email"] = ["An account with this address already exists. Sign in instead."]
            if errors:
                return Response(errors, status=status.HTTP_400_BAD_REQUEST)

            user = User.objects.create_user(
                email=invitation.email,
                password=password,
                full_name=full_name,
                phone=phone,
                region=invitation.region,
                ministry=invitation.ministry,
            )
            for role in invitation.system_roles.all():
                UserRole.objects.create(user=user, role=role, granted_by=invitation.invited_by)
            if invitation.event_id and invitation.event_role_id:
                EventUserAssignment.objects.create(
                    event=invitation.event,
                    user=user,
                    role=invitation.event_role,
                    assigned_by=invitation.invited_by,
                )

            invitation.accepted_at = timezone.now()
            invitation.accepted_user = user
            invitation.save(update_fields=["accepted_at", "accepted_user"])
            forget(user)

        record(
            "users.create",
            f"{user.full_name} accepted their invitation and joined the portal.",
            actor=user,
            request=request,
            event=invitation.event,
            target=user,
        )
        return Response({"email": user.email}, status=status.HTTP_201_CREATED)
