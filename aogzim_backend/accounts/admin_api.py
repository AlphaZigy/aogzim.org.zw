"""
Managing people, from inside the portal.

Everything here was previously only possible in the Django admin. That is the
wrong place for it: the Django admin is a developer's tool that happens to be
usable, it shows the database rather than the job, and giving a church
administrator a superuser account so they can add an organiser is how one
mis-click deletes a table.

So: create an organiser, edit them, disable them, grant and revoke roles, and
assign them to events — each behind its own permission from the catalogue, each
audited, and none of it requiring Django admin access.

Two rules the whole module turns on.

**Nobody can promote themselves.** Granting roles needs `roles.manage`, and a
user may not change their own roles at all — see `ManageRoles`. Nor can
anyone but a superuser grant System Administrator.

**Disabling is not deleting.** A person who leaves keeps their audit trail;
`is_active` goes false and every token they hold stops working on the next
request. There is no delete endpoint, deliberately.
"""

from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from audit.record import record

from .access import cannot_give_system_roles, forget, grants
from .api import HasPermission, method_permissions
from .models import AccessToken, Role, User, UserRole
from .permissions import CATALOGUE


# ------------------------------------------------------------- serializers --


class PersonSerializer(serializers.ModelSerializer):
    roles = serializers.SerializerMethodField()
    events = serializers.SerializerMethodField()
    permission_count = serializers.SerializerMethodField()
    last_seen = serializers.DateTimeField(source="last_login", read_only=True)
    region_name = serializers.CharField(source="region.name", read_only=True, default="")
    ministry_name = serializers.CharField(source="ministry.name", read_only=True, default="")

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "full_name",
            "phone",
            "is_active",
            "is_staff",
            "is_superuser",
            "two_factor_enabled",
            "date_joined",
            "last_seen",
            "roles",
            "events",
            "permission_count",
            "region",
            "region_name",
            "ministry",
            "ministry_name",
        ]
        read_only_fields = ["id", "date_joined", "last_seen", "is_superuser"]

    def get_roles(self, user):
        return [
            {"slug": entry.role.slug, "name": entry.role.name, "all_events": entry.role.all_events}
            for entry in user.user_roles.select_related("role")
        ]

    def get_events(self, user):
        return [
            {
                "id": assignment.event_id,
                "name": assignment.event.name,
                "role": assignment.role.name if assignment.role else "",
            }
            for assignment in user.event_assignments.select_related("event", "role")
        ]

    def get_permission_count(self, user):
        if user.is_superuser:
            return len(CATALOGUE)
        return len(grants(user)[0])


class NewPersonSerializer(serializers.Serializer):
    """
    Creating an organiser.

    No password field. An account is created without one and the person sets
    it through the ordinary sign-in flow — a password typed by an
    administrator is a password two people know, and it is almost always the
    church's name with a number after it.
    """

    email = serializers.EmailField(max_length=254)
    full_name = serializers.CharField(max_length=150)
    phone = serializers.CharField(max_length=40, required=False, allow_blank=True, default="")
    roles = serializers.ListField(
        child=serializers.SlugField(), required=False, default=list
    )

    def validate_email(self, value):
        email = value.strip().lower()
        if User.objects.filter(email=email).exists():
            raise serializers.ValidationError("Somebody already has that address.")
        return email


class RoleDetailSerializer(serializers.ModelSerializer):
    permissions = serializers.SerializerMethodField()
    people = serializers.SerializerMethodField()

    class Meta:
        model = Role
        fields = [
            "id",
            "slug",
            "name",
            "description",
            "kind",
            "region_scoped",
            "all_events",
            "is_system",
            "permissions",
            "people",
        ]

    def get_permissions(self, role):
        return sorted(permission.code for permission in role.permissions.all())

    def get_people(self, role):
        return role.user_roles.count()


# -------------------------------------------------------------------- views --


class PeopleList(APIView):
    """Everyone who can reach the portal, and adding another."""

    permission_classes = [method_permissions(GET="users.view", POST="users.create")]

    # These are about people, not about one event, so there is no event to
    # resolve — but the class still has to be asked.
    def get_event(self):
        return None

    def get(self, request):
        people = (
            User.objects.select_related("region", "ministry").prefetch_related(
                "user_roles__role", "event_assignments__event", "event_assignments__role"
            )
            .annotate(role_count=Count("user_roles"))
            .order_by("full_name", "email")
        )

        if search := (request.query_params.get("q") or "").strip():
            people = people.filter(
                Q(full_name__icontains=search) | Q(email__icontains=search)
            )
        if request.query_params.get("active") == "true":
            people = people.filter(is_active=True)
        if role := request.query_params.get("role"):
            people = people.filter(user_roles__role__slug=role)

        return Response(PersonSerializer(people.distinct(), many=True).data)

    def post(self, request):
        form = NewPersonSerializer(data=request.data)
        form.is_valid(raise_exception=True)

        wanted = form.validated_data["roles"]
        if wanted:
            problem = cannot_give_system_roles(request.user, Role.objects.filter(slug__in=wanted))
            if problem:
                return Response({"detail": problem}, status=status.HTTP_403_FORBIDDEN)

        person = User.objects.create_user(
            email=form.validated_data["email"],
            password=None,
            full_name=form.validated_data["full_name"].strip(),
            phone=form.validated_data["phone"],
        )
        # No usable password until they set one. `set_unusable_password` is
        # what makes "no password yet" different from "empty password".
        person.set_unusable_password()
        person.save(update_fields=["password"])

        if wanted:
            _apply_roles(person, wanted, request.user)

        record(
            "users.create",
            f"{request.user.get_full_name()} created an account for "
            f"{person.full_name} ({person.email})"
            + (f" with the role(s) {', '.join(wanted)}." if wanted else "."),
            request=request,
            target=person,
        )
        return Response(PersonSerializer(person).data, status=status.HTTP_201_CREATED)


class PersonDetail(APIView):
    """One person: their details, and whether they may still sign in."""

    permission_classes = [method_permissions(GET="users.view", PATCH="users.update")]

    def get_event(self):
        return None

    def get_person(self):
        return get_object_or_404(User, pk=self.kwargs["pk"])

    def get(self, request, pk):
        return Response(PersonSerializer(self.get_person()).data)

    def patch(self, request, pk):
        person = self.get_person()
        if person.is_superuser and not request.user.is_superuser:
            # Turning off the developer's two-step sign-in is an access change
            # like any other; the events team manages everyone but them.
            return Response(
                {"detail": "Only the developer (a superuser) can edit a superuser's account."},
                status=status.HTTP_403_FORBIDDEN,
            )
        changed = []

        for field in ["full_name", "phone", "two_factor_enabled"]:
            if field in request.data:
                value = request.data[field]
                if field == "two_factor_enabled":
                    value = bool(value)
                elif isinstance(value, str):
                    value = value.strip()
                if getattr(person, field) != value:
                    setattr(person, field, value)
                    changed.append(f"{field} -> {value}")

        # Region and ministry, by id; null clears. A Ministry Organiser's
        # region is what confines them, so a change here is a change of access
        # and is audited like one.
        from org.models import Ministry, Region

        for field, model in (("region", Region), ("ministry", Ministry)):
            if field in request.data:
                wanted = request.data[field]
                value = get_object_or_404(model, pk=wanted) if wanted else None
                if getattr(person, field) != value:
                    setattr(person, field, value)
                    changed.append(f"{field} -> {value.name if value else 'none'}")

        if changed:
            person.save()
            forget(person)
            record(
                "users.update",
                f"{request.user.get_full_name()} edited {person.full_name}: "
                + ", ".join(changed),
                request=request,
                target=person,
            )
        return Response(PersonSerializer(person).data)


class PersonAccess(APIView):
    """
    Turning an account on or off.

    Its own permission and its own endpoint, because it is a different act
    from editing a phone number: it takes someone's access away, and it should
    read that way in the audit log.
    """

    permission_classes = [HasPermission]
    required_permission = "users.disable"

    def get_event(self):
        return None

    def post(self, request, pk):
        person = get_object_or_404(User, pk=pk)
        wanted = bool(request.data.get("is_active"))

        if person == request.user and not wanted:
            return Response(
                {"detail": "You cannot disable your own account."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if person.is_superuser and not wanted and not request.user.is_superuser:
            return Response(
                {"detail": "Only a superuser can disable a superuser."},
                status=status.HTTP_403_FORBIDDEN,
            )

        if person.is_active == wanted:
            return Response(PersonSerializer(person).data)

        person.is_active = wanted
        person.save(update_fields=["is_active"])
        forget(person)

        if not wanted:
            # Their sessions end now, not whenever the token happens to expire.
            # Authentication also re-checks `is_active` on every request, so
            # this is belt and braces — but a revoked row is the one an
            # administrator can see in the admin and be sure about.
            AccessToken.objects.filter(user=person, revoked_at__isnull=True).update(
                revoked_at=timezone.now()
            )

        record(
            "users.disable",
            f"{request.user.get_full_name()} "
            + ("re-enabled" if wanted else "disabled")
            + f" {person.full_name} ({person.email}).",
            request=request,
            target=person,
        )
        return Response(PersonSerializer(person).data)


class ManageRoles(APIView):
    """
    Which roles somebody holds.

    Two guards worth naming. A person may not change **their own** roles, so
    nobody can quietly widen their own access; and only a superuser may grant
    or take away System Administrator (`access.cannot_give_system_roles`). The
    events team appoints everybody else, each other and treasurers included.
    """

    permission_classes = [HasPermission]
    required_permission = "roles.manage"

    def get_event(self):
        return None

    def put(self, request, pk):
        person = get_object_or_404(User, pk=pk)

        if person == request.user:
            return Response(
                {
                    "detail": (
                        "You cannot change your own roles. Ask another administrator "
                        "— this is what stops an account quietly widening its own access."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        wanted = request.data.get("roles")
        if not isinstance(wanted, list):
            return Response(
                {"roles": "Send the complete list of role slugs this person should hold."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        roles = list(Role.objects.filter(slug__in=wanted))
        unknown = set(wanted) - {role.slug for role in roles}
        if unknown:
            return Response(
                {"roles": f"No such role: {', '.join(sorted(unknown))}."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        problem = cannot_give_system_roles(request.user, roles, person=person)
        if problem:
            return Response({"detail": problem}, status=status.HTTP_403_FORBIDDEN)

        before = sorted(entry.role.name for entry in person.user_roles.select_related("role"))
        _apply_roles(person, wanted, request.user)
        after = sorted(role.name for role in roles)

        if before != after:
            record(
                "roles.manage",
                f"{request.user.get_full_name()} set {person.full_name}'s roles to "
                + (", ".join(after) if after else "none")
                + f" (was {', '.join(before) if before else 'none'}).",
                request=request,
                target=person,
                changes={"roles": [before, after]},
            )
        return Response(PersonSerializer(person).data)


class RoleList(APIView):
    """The roles that exist, and what each one may do."""

    permission_classes = [HasPermission]
    required_permission = "users.view"

    def get_event(self):
        return None

    def get(self, request):
        roles = Role.objects.prefetch_related("permissions", "user_roles").order_by("name")
        return Response(
            {
                "roles": RoleDetailSerializer(roles, many=True).data,
                # The catalogue, so the interface can explain what a permission
                # means rather than showing a bare dotted code.
                "permissions": [
                    {"code": code, "label": label, "group": group, "event_scoped": scoped}
                    for code, label, group, scoped in CATALOGUE
                ],
            }
        )


def _apply_roles(person, slugs, actor):
    """Sets somebody's roles to exactly this list."""
    roles = list(Role.objects.filter(slug__in=slugs))

    person.user_roles.exclude(role__in=roles).delete()
    for role in roles:
        UserRole.objects.get_or_create(
            user=person, role=role, defaults={"granted_by": actor}
        )

    # Grants are cached for a minute. Without this a revoked role stays in
    # force while the administrator watches, which reads as a broken system.
    forget(person)
